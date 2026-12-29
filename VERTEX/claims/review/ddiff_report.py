"""Turning ddiff's findings into readable text, markdown (for pull-request comments) and JSON."""
import ast
import json
import re

_PARAM = re.compile(r'param(\d+)(?!\d)')


def param_names(fn):
    if fn is None: return []
    a = fn.args
    return [x.arg for x in a.posonlyargs + a.args]


def atom(a, names):
    """'param1.lower()' -> 'title.lower()'; 'name:os.path' -> 'os.path'; 'const:3' -> '3'; 'op:+' -> '+'"""
    if a.startswith('const:'): return a[6:]
    if a.startswith('op:'): return 'operator ' + a[3:]
    a = _PARAM.sub(lambda m: names[int(m.group(1))] if int(m.group(1)) < len(names) else m.group(0), a)
    a = a.replace('name:', '').replace('kw:', '').replace('param**', '**kwargs').replace('param*', '*args')
    a = re.sub(r'#(\d+)', r'[\1]', a)                   # tuple element
    return a


LEGEND = ('How to read this: `iter(x)` = an item of `x` (as in a loop), `f(x)` = something computed by calling `f` '
          'on `x`, `[]` = an element taken out of something.')


def sink(k, names):
    """name a sink in words"""
    if k == 'return': return 'what it returns'
    if k == 'yield': return 'what it yields'
    if k == 'raise': return 'what it raises'
    if k == 'store []': return 'the value it stores into an item'
    if k.startswith('store .'): return f'the value it stores in `.{k[7:]}`'
    m = re.match(r'default of param(\d+)$', k)
    if m:
        i = int(m.group(1))
        return f'the default value of `{names[i]}`' if i < len(names) else f'a default value (parameter {i + 1})'
    m = re.match(r'default of kw:(\w+)$', k)
    if m: return f'the default value of `{m.group(1)}`'
    m = re.match(r'arg(\d+) of (.+)$', k)
    if m: return f'argument {int(m.group(1)) + 1} it passes to `{m.group(2)}`'
    m = re.match(r'(\*\*|\w+)= of (.+)$', k)
    if m: return f'`{m.group(1)}=` it passes to `{m.group(2)}`'
    return k


def _short(x, n=48):
    return x if len(x) <= n else x[:n - 1] + '…'


def finding(f, names, limit=3):
    k, what, plus, minus = f
    s = sink(k, names)
    def lst(xs):
        xs = sorted(xs, key=lambda a: (a.startswith(('const:', 'op:')), len(a), a))   # real sources first, short first
        return ', '.join(f'`{_short(atom(x, names))}`' for x in xs[:limit]) + (f' (+{len(xs) - limit} more)' if len(xs) > limit else '')
    if what == 'sink added': return f'new: {s}' + (f' (from {lst(plus)})' if plus else '')
    if what == 'sink removed': return f'gone: {s}' + (f' (was from {lst(minus)})' if minus else '')
    parts = []
    if plus: parts.append(f'now also uses {lst(plus)}')
    if minus: parts.append(f'no longer uses {lst(minus)}')
    return f'{s} changed: ' + '; '.join(parts)


# ------------------------------------------------------------------ text
def text(result):
    out = []
    for fr in result['files']:
        out.append(f'== {fr["path"]} ({fr["status"]})')
        if fr.get('error'): out.append(f'   could not analyse: {fr["error"]}'); continue
        pub = fr.get('public')
        if pub is not None:
            if not pub['items']:
                out.append('   public behaviour unchanged' + (f' ({pub["internal"]} private functions changed internally)' if pub['internal'] else ''))
            for it in pub['items']: out += ['   ' + line for line in item_lines(it)]
        if fr.get('functions') is not None and result.get('view') in ('function', 'both'):
            shown = {(it['name'], tuple(it.get('findings', []))) for it in (pub or {}).get('items', [])}
            extra = [it for it in fr['functions'] if (it['name'], tuple(it.get('findings', []))) not in shown]
            if result.get('view') == 'both' and extra: out.append('   -- where the changes were made (per function):')
            for it in extra: out += ['   ' + line for line in item_lines(it)]
    if any(f.get('public', {}).get('items') or f.get('functions') for f in result['files']): out.append('\n' + LEGEND)
    return '\n'.join(out)


def item_lines(it):
    head = f'{it["name"]}: {it["kind"]}'
    if it['kind'] == 'changed':
        head = f'{it["name"]}: ' + ('control flow changed' if it.get('control') else 'values changed')
        if it.get('via'): head += f' (through {", ".join(it["via"])})'
    if it['kind'] == 'helpers':
        head = f'private {it["name"]} changed; reaches {len(it["entries"])} public function(s): {", ".join(it["entries"][:8])}'
    return [head] + ['    ' + x for x in it.get('findings', [])]


# ------------------------------------------------------------------ markdown (pull-request comment)
MAX_ITEMS = 10
GROUPED = {'added': 'New', 'removed': 'Removed', 'added (may override an inherited version)':
           'New private methods in classes that inherit (could override a parent method)'}


def _file_items(items, per_file, per_item):
    """markdown lines for one file: important items first, adds/removes grouped into single lines"""
    out, groups = [], {}
    main = [it for it in items if it['kind'] not in GROUPED]
    for it in items:
        if it['kind'] in GROUPED: groups.setdefault(it['kind'], []).append(it['name'])
    for it in main[:per_file]:
        lines = item_lines(it)
        name = lines[0].split(':')[0]
        out.append(f'- `{name}`' + lines[0][len(name):])
        for x in lines[1:][:per_item]: out.append(f'  - {x.strip()}')
        if len(lines) - 1 > per_item: out.append(f'  - … and {len(lines) - 1 - per_item} more')
    if len(main) > per_file: out.append(f'- … and {len(main) - per_file} more changed functions (see details)')
    for kind, label in GROUPED.items():
        if kind in groups:
            ns = groups[kind]
            out.append(f'- {label}: ' + ', '.join(f'`{n}`' for n in ns[:8]) + (f' and {len(ns) - 8} more' if len(ns) > 8 else ''))
    return out

def markdown(result, title='ddiff: what this change does to behaviour'):
    files = result['files']
    analysed = [f for f in files if not f.get('error')]
    changed = [f for f in analysed if f.get('public') and f['public']['items']]
    quiet = [f for f in analysed if f.get('public') is not None and not f['public']['items']]
    n_items = sum(len(f['public']['items']) for f in changed)
    out = [f'### {title}', '']
    if not files:
        out.append('No Python files changed.'); return '\n'.join(out)
    if not changed:
        out.append(f'**No public behaviour change** in {len(analysed)} changed Python file(s). '
                   'Every change is internal (refactoring) as far as ddiff can tell.')
    else:
        out.append(f'**{n_items} public behaviour change(s)** in {len(changed)} of {len(analysed)} changed Python file(s).')
    out.append('')
    for f in changed:
        out.append(f'**`{f["path"]}`**' + (f' ({f["status"]})' if f['status'] != 'modified' else ''))
        out += _file_items(f['public']['items'], per_file=MAX_ITEMS, per_item=3)
        out.append('')
    if quiet:
        out.append('Refactoring only (no public behaviour change): ' + ', '.join(f'`{f["path"]}`' for f in quiet))
        out.append('')
    errs = [f for f in files if f.get('error')]
    if errs:
        out.append('Not analysed: ' + ', '.join(f'`{f["path"]}` ({f["error"]})' for f in errs)); out.append('')
    det = [f for f in analysed if f.get('functions')]
    if det:
        out.append('<details><summary>Per-function details (where each change was made)</summary>')
        out.append('')
        for f in det:
            out.append(f'**`{f["path"]}`**')
            out += _file_items(f['functions'], per_file=2 * MAX_ITEMS, per_item=3)
            out.append('')
        out.append('</details>')
        out.append('')
    out.append(f'<sub>{LEGEND}</sub>')
    out.append('')
    out.append('<sub>ddiff compares what each function computes from its inputs, not its text, so renames, '
               'reformatting and moving code into helpers do not count as changes. It does not run the code: '
               'review anything it flags.</sub>')
    return '\n'.join(out)


def to_json(result):
    return json.dumps(result, indent=1, default=str)
