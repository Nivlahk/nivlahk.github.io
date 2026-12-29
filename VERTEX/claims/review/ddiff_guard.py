"""The refactor guard: after an edit, check that behaviour changed only where it was meant to.

An agent (or a person) says which functions it meant to change. Every other function must keep its behaviour:
renaming, reformatting and restructuring are fine, computing something different is not. Module-level code
(imports, constants, class attributes) is checked too."""
import ast
import fnmatch

from . import analyze, core, report


def _matches(patterns, path, qname):
    simple = qname.split('.')[-1].split('@')[0]
    for p in patterns:
        if '::' in p:
            pf, pq = p.split('::', 1)
            if fnmatch.fnmatch(path, pf) and (fnmatch.fnmatch(qname, pq) or fnmatch.fnmatch(simple, pq)): return True
        elif fnmatch.fnmatch(qname, p) or fnmatch.fnmatch(simple, p) or fnmatch.fnmatch(path, p):
            return True
    return False


def _module_level(src):
    """order-insensitive set of top-level statements that are not functions (and class-level non-method statements)"""
    out = []
    try: tree = core.normalize(src)
    except SyntaxError: return None
    def type_checking(s):
        return isinstance(s, ast.If) and 'TYPE_CHECKING' in ast.unparse(s.test)
    for s in tree.body:
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)): continue
        if isinstance(s, (ast.Import, ast.ImportFrom)) or type_checking(s): continue   # imports alone change nothing
        if isinstance(s, ast.Try) and all(isinstance(x, (ast.Import, ast.ImportFrom)) for x in s.body): continue
        if isinstance(s, ast.AnnAssign) and s.value is None: continue                  # annotation only
        if isinstance(s, ast.Expr) and isinstance(getattr(s, 'value', None), ast.Constant): continue   # docstring
        if isinstance(s, ast.ClassDef):
            out.append(f'class {s.name}({", ".join(ast.unparse(b) for b in s.bases)})')
            for c in s.body:
                if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef)): continue
                if isinstance(c, ast.Expr) and isinstance(getattr(c, 'value', None), ast.Constant): continue
                out.append(f'{s.name}: ' + ast.dump(c, annotate_fields=False))
            continue
        out.append(ast.dump(s, annotate_fields=False))
    return sorted(out)


def check(pairs, allow, allow_module=False, timeout=60):
    """pairs: [(path, status, old_src, new_src)] -> result dict with 'ok', 'violations', 'allowed', 'refactored', 'added'"""
    violations, allowed, refactored, added, notes = [], [], [], [], []
    for path, status, old, new in pairs:
        old = old or ''; new = new or ''
        try:
            if old and new: old, _ = core.align_renames(old, new)      # consistent private renames are refactoring
        except SyntaxError:
            pass
        try:
            items = analyze._with_timeout(timeout, analyze.function_items, old, new)
            all_changed = analyze._with_timeout(timeout, core.compare, old, new)
        except analyze.Timeout:
            violations.append({'path': path, 'name': '(whole file)', 'why': [f'could not be checked within {timeout}s']}); continue
        except SyntaxError as e:
            violations.append({'path': path, 'name': '(whole file)', 'why': [f'syntax error: {e.msg} (line {e.lineno})']}); continue
        flagged = set()
        for it in items:
            q = it['name']; flagged.add(q)
            if it['kind'] == 'added': added.append(f'{path}::{q}'); continue
            entry = {'path': path, 'name': q, 'why': (['removed'] if it['kind'] == 'removed' else
                                                      (['control flow changed'] if it.get('control') else []) + it.get('findings', []))}
            (allowed if _matches(allow, path, q) else violations).append(entry)
        for q, r in all_changed.items():
            if q not in flagged and r['kind'] == 'changed': refactored.append(f'{path}::{q}')
        if not allow_module and not _matches(allow, path, '<module>'):
            ma, mb = _module_level(old), _module_level(new)
            if ma is not None and mb is not None and ma != mb and status == 'modified':
                gone = [x for x in ma if x not in mb]; came = [x for x in mb if x not in ma]
                violations.append({'path': path, 'name': '<module>', 'why': [
                    f'module-level code changed ({len(came)} statement(s) added or changed, {len(gone)} removed): '
                    'constants, class attributes or code outside functions. Allow with --allow-module or "<module>".']})
    return {'ok': not violations, 'violations': violations, 'allowed': allowed, 'refactored': refactored, 'added': added}


def text(res):
    out = ['ddiff guard: ' + ('PASS: behaviour changed only where allowed' if res['ok'] else
                              'FAIL: behaviour changed outside the allowed functions')]
    for v in res['violations']:
        out.append(f'  ✗ {v["path"]}::{v["name"]}')
        out += [f'      {w}' for w in v['why'][:6]]
    if res['allowed']: out.append('  changed as intended: ' + ', '.join(f'{a["path"]}::{a["name"]}' for a in res['allowed']))
    if res['refactored']: out.append('  restructured, same behaviour: ' + ', '.join(res['refactored'][:20]) + (' ...' if len(res['refactored']) > 20 else ''))
    if res['added']: out.append('  new functions: ' + ', '.join(res['added'][:20]))
    return '\n'.join(out)
