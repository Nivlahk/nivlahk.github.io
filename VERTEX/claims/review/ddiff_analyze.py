"""Run ddiff on one pair of files and on sets of files, turning core results into report items."""
import ast
import signal
import time

from . import core, report


class Timeout(Exception):
    pass


def _with_timeout(seconds, fn, *args):
    """run fn(*args) with a time limit (main thread only; elsewhere it just runs)"""
    def handler(*_): raise Timeout()
    try:
        old = signal.signal(signal.SIGALRM, handler)
    except ValueError:
        return fn(*args)
    signal.alarm(int(seconds))
    try:
        return fn(*args)
    finally:
        signal.alarm(0); signal.signal(signal.SIGALRM, old)


def _funcs(src):
    try: return core.functions(src)
    except SyntaxError: return {}


def function_items(old_src, new_src):
    """per-function view: functions whose behaviour changed, were added or removed"""
    res = core.compare(old_src, new_src)
    FA, FB = _funcs(old_src), _funcs(new_src)
    items = []
    for q, r in res.items():
        if r['kind'] != 'changed':
            items.append({'name': q, 'kind': r['kind']}); continue
        if not (r['control'] or r['full']): continue
        names = report.param_names(FB.get(q) or FA.get(q))
        items.append({'name': q, 'kind': 'changed', 'control': r['control'],
                      'findings': [report.finding(f, names) for f in r['full'][:8]], 'raw': r['full']})
    return items


def public_items(old_src, new_src):
    r = core.public_compare(old_src, new_src)
    FA, FB = _funcs(old_src), _funcs(new_src)
    grouped = {q for kind, _, qs in r['causes'] if kind == 'helpers' for q in qs}
    items = []
    for kind, what, qs in r['causes']:
        if kind == 'helpers':
            e0 = r['entries'][qs[0]]
            names = report.param_names(FB.get(qs[0]) or FA.get(qs[0]))
            items.append({'name': what, 'kind': 'helpers', 'entries': qs,
                          'findings': [f'in `{qs[0]}`: ' + report.finding(f, names) for f in e0['full'][:4]]})
    for q, e in r['entries'].items():
        if q in grouped: continue
        if e['kind'] != 'changed': items.append({'name': q, 'kind': e['kind']}); continue
        names = report.param_names(FB.get(q) or FA.get(q))
        items.append({'name': q, 'kind': 'changed', 'control': e['control'], 'via': e['via'],
                      'findings': [report.finding(f, names) for f in e['full'][:8]], 'raw': e['full']})
    return {'items': items, 'internal': len(r['internal_changed']),
            'renames': [f'{a} -> {b}' for _, a, b in r['renames']]}


def module_level_item(old_src, new_src):
    """a report item if module-level code (top-level statements, constants, class attributes) changed"""
    from . import guard
    ma, mb = guard._module_level(old_src), guard._module_level(new_src)
    if ma is None or mb is None or ma == mb: return None
    came = len([x for x in mb if x not in ma]); gone = len([x for x in ma if x not in mb])
    return {'name': '<module level>', 'kind': 'module code changed',
            'findings': [f'{came} top-level statement(s) new or changed, {gone} removed '
                         '(constants, class attributes or code that runs outside functions)']}


def pair_renames(items, FA, FB):
    """a removed and an added function with similar bodies -> one 'renamed' item"""
    import difflib
    rem = [it for it in items if it['kind'] == 'removed' and it['name'] in FA]
    add = [it for it in items if it['kind'] == 'added' and it['name'] in FB]
    used = set()
    for r in rem:
        best, score = None, 0.0
        na = core.norm(FA[r['name']])
        for x in add:
            if id(x) in used: continue
            sc = difflib.SequenceMatcher(None, na, core.norm(FB[x['name']]), autojunk=False).quick_ratio()
            if sc > score: best, score = x, sc
        if best is not None and score >= 0.75:
            used.add(id(best)); used.add(id(r))
            same = core.norm(FA[r['name']]) == core.norm(FB[best['name']])
            items.append({'name': f'{r["name"]} -> {best["name"]}', 'kind': 'renamed' if same else 'renamed and changed'})
    return [it for it in items if id(it) not in used]


def analyse_pair(path, status, old_src, new_src, view='both', timeout=60):
    """-> a file result for the report"""
    fr = {'path': path, 'status': status}
    t0 = time.time()
    if old_src is None: old_src = ''
    if new_src is None: new_src = ''
    try:
        ast.parse(old_src); ast.parse(new_src)
    except SyntaxError as e:
        fr['error'] = f'syntax error: {e.msg} (line {e.lineno})'; return fr
    try:
        if view in ('public', 'both'):
            fr['public'] = _with_timeout(timeout, public_items, old_src, new_src)
        if view in ('function', 'both'):
            fr['functions'] = _with_timeout(timeout, function_items, old_src, new_src)
    except Timeout:
        # fall back to the per-function view, which is cheaper
        fr.pop('public', None)
        try:
            fr['functions'] = _with_timeout(timeout, function_items, old_src, new_src)
            fr['public'] = {'items': [dict(it) for it in fr['functions']], 'internal': 0, 'renames': [],
                            'note': 'public view timed out; showing per-function results'}
        except Timeout:
            fr['error'] = f'took longer than {timeout}s'
    except (RecursionError, MemoryError):
        fr.pop('public', None)
        try:
            fr['functions'] = _with_timeout(timeout, function_items, old_src, new_src)
            fr['public'] = {'items': [dict(it) for it in fr['functions']], 'internal': 0, 'renames': [],
                            'note': 'public view ran out of memory; showing per-function results'}
        except (Timeout, RecursionError, MemoryError):
            fr['error'] = 'too large or deeply nested to analyse'
    if 'error' not in fr and status == 'modified':
        mi = module_level_item(old_src, new_src)
        if mi:
            if fr.get('public') is not None: fr['public']['items'].append(mi)
            if fr.get('functions') is not None: fr['functions'].append(dict(mi))
    if 'error' not in fr:
        FA, FB = _funcs(old_src), _funcs(new_src)
        for key in ('public', 'functions'):
            if key == 'public' and fr.get('public'): fr['public']['items'] = pair_renames(fr['public']['items'], FA, FB)
            if key == 'functions' and fr.get('functions'): fr['functions'] = pair_renames(fr['functions'], FA, FB)
    fr['seconds'] = round(time.time() - t0, 2)
    return fr
