"""Harder token-cost benchmark: the same 60 bugs, now hidden among harmless refactors AND intended behaviour changes.

Each PR has a description that lists 2 intended behaviour changes (made by us in other functions, so ddiff flags
them too). The real bug is not described. The model must find the behaviour change that the description does
not account for. Intended changes are of two kinds that look like real edits:
  constant   a number in a function changed (e.g. a limit 10 -> 20)    -> ddiff: values changed
  guard      'if <param> is None: return None' added at the top       -> ddiff: control flow changed
"""
import ast, difflib, json, random, re
import ddiff
exec(open('build_tokenbench.py').read().split('\nTASK = (')[0])          # helpers only, not the old build

random.seed(11)
OLD = {t['id']: t for t in json.load(open('tokenbench_tasks.json'))}
N_DECOYS, N_INTENDED, MAX_DIFF_LINES = 3, 2, 450


def intended_constant(src, fn):
    lines = src.splitlines(keepends=True)
    doc = ast.get_docstring(fn) is not None
    body = fn.body[1:] if doc else fn.body
    cands = [n for s in body for n in ast.walk(s) if isinstance(n, ast.Constant) and type(n.value) in (int, float)
             and not isinstance(n.value, bool) and n.lineno == n.end_lineno and n.value not in (0, 1, -1)]
    if not cands: return None
    n = random.choice(cands); i = n.lineno - 1; line = lines[i]
    old = line[n.col_offset:n.end_col_offset]
    new = repr(n.value * 2) if isinstance(n.value, int) else repr(round(n.value * 2, 6))
    lines[i] = line[:n.col_offset] + new + line[n.end_col_offset:]
    return ''.join(lines), f'the constant {old} on the line `{line.strip()}` is changed to {new}'


def intended_string(src, fn):
    lines = src.splitlines(keepends=True)
    doc = ast.get_docstring(fn) is not None
    body = fn.body[1:] if doc else fn.body
    inside_f = {id(v) for s in body for n in ast.walk(s) if isinstance(n, ast.JoinedStr) for v in ast.walk(n)}
    cands = [n for s in body for n in ast.walk(s) if isinstance(n, ast.Constant) and isinstance(n.value, str)
             and id(n) not in inside_f and n.lineno == n.end_lineno and 3 <= len(n.value) <= 40
             and n.value.replace(' ', '').replace('_', '').isalnum() and n.value.strip() == n.value]
    random.shuffle(cands)
    for n in cands:
        i = n.lineno - 1; line = lines[i]; seg = line[n.col_offset:n.end_col_offset]
        if seg[0] not in '\'"' or seg[-1] != seg[0] or seg[1:-1] != n.value: continue
        q = seg[0]; new = f'{q}{n.value}_v2{q}' if ' ' not in n.value else f'{q}{n.value} (v2){q}'
        lines[i] = line[:n.col_offset] + new + line[n.end_col_offset:]
        return ''.join(lines), f'the string {seg} on the line `{line.strip()}` is changed to {new}'
    return None


def intended_guard(src, fn):
    lines = src.splitlines(keepends=True)
    params = [a.arg for a in fn.args.posonlyargs + fn.args.args if a.arg not in ('self', 'cls')]
    if not params: return None
    p = params[0]
    doc = ast.get_docstring(fn) is not None
    body = fn.body[1:] if doc else fn.body
    if not body: return None
    first = body[0]
    if any(isinstance(n, ast.Compare) and isinstance(n.left, ast.Name) and n.left.id == p for n in ast.walk(fn)): return None
    ind = ' ' * first.col_offset
    i = first.lineno - 1
    if first.decorator_list if hasattr(first, 'decorator_list') else False: return None
    lines[i:i] = [f'{ind}if {p} is None:\n', f'{ind}    return None\n']
    return ''.join(lines), f'it now returns None immediately when `{p}` is None'


def apply(item, fname, maker):
    """apply maker to the first leaf function named fname in item's new source; returns description or None"""
    cur = item[2]
    fn = next((g for g in leaf_functions(cur) if g.name == fname), None)
    if fn is None: return None
    r = maker(cur, fn)
    if r is None: return None
    new, desc = r
    try: res = ddiff.compare(cur, new)
    except Exception: return None
    if not any(x['kind'] == 'changed' and (x['control'] or x['full']) for x in res.values()): return None
    item[2] = new
    return desc


TASK = ('Review this pull request. Its description says what it is meant to do:\n\n{desc}\n\n'
        'Everything else is meant to be a pure refactor with no behaviour change. In fact the diff contains exactly '
        'one more behaviour change that the description does not mention (a bug). Which function is it?\n'
        'Answer with JSON only: {{"function": "<function name, Class.method for methods>", "why": "<one sentence>"}}\n\n')

tasks = []
for bid, old in OLD.items():
    P = pairs(bid)
    truth = old['truth']
    tnames = {t.split('.')[-1] for t in truth}
    used, intended, decoys = set(tnames), [], []
    for item in P:
        rel = item[0]
        cands = [fn.name for fn in leaf_functions(item[2]) if fn.end_lineno - fn.lineno >= 3]
        random.shuffle(cands)
        for name in cands:
            if name in used or cands.count(name) > 1: continue
            if len(intended) < N_INTENDED:
                want_values = not any('returns None' not in d for _, _, d in intended)
                makers = [intended_constant, intended_string] if want_values else [intended_guard]
                for mk in makers:
                    d = apply(item, name, mk)
                    if d: intended.append((rel, name, d)); used.add(name); break
                if name in used: continue
            if len(decoys) < N_DECOYS:
                fn = next(g for g in leaf_functions(item[2]) if g.name == name)
                new = decoy(item[2], fn)
                if new: item[2] = new; decoys.append(f'{rel}::{name}'); used.add(name)
    if len(intended) < N_INTENDED or len(decoys) < 2: continue
    diff = []
    for rel, fixed, buggy in P:
        diff += difflib.unified_diff(fixed.splitlines(), buggy.splitlines(), f'a/{rel}', f'b/{rel}', n=3, lineterm='')
    if len(diff) > MAX_DIFF_LINES: continue
    diff = '\n'.join(diff)
    desc = 'This PR tidies up the code (renames, small refactors) and makes these intended behaviour changes:\n' + \
           '\n'.join(f'{i + 1}. In `{n}` ({rel}): {d}.' for i, (rel, n, d) in enumerate(intended))
    rep_lines, flagged, code = [], [], []
    for rel, fixed, buggy in P:
        text, fl = report(ddiff.compare(fixed, buggy))
        rep_lines.append(f'--- {rel}\n{text}'); flagged += [(rel, q, buggy) for q in fl]
    rep = '\n'.join(rep_lines)
    for rel, q, buggy in flagged:
        s = func_src(buggy, q)
        if s: code.append(f'# {rel} :: {q}\n{s}')
    head = TASK.format(desc=desc)
    tasks.append({'id': bid, 'class': old['class'], 'truth': truth, 'decoys': decoys, 'intended': intended,
                  'ddiff_flags_truth': any(q in truth for _, q, _ in flagged), 'n_flagged': len(flagged),
                  'prompts': {'diff': head + diff, 'diff+ddiff': head + diff + '\n\n' + rep,
                              'ddiff+code': head + rep + ('\n\nCode of the flagged functions (new version):\n\n' + '\n\n'.join(code) if code else '')}})

json.dump(tasks, open('tokenbench2_tasks.json', 'w'), indent=1)
import statistics as st
print(len(tasks), 'tasks', {c: sum(t['class'] == c for t in tasks) for c in ('values', 'control')})
print('ddiff flags the true function in', sum(t['ddiff_flags_truth'] for t in tasks), '; flagged functions per task',
      st.mean(t['n_flagged'] for t in tasks))
print('decoys flagged', sum(any(d.split('::')[-1] == q.split('.')[-1] for d in t['decoys'] for q in re.findall(r'^(\S+?):', t['prompts']['diff+ddiff'].split('ddiff report')[1], re.M)) for t in tasks))
print('intended kinds', sum('constant' in d for t in tasks for _, _, d in t['intended']), 'constant,',
      sum('string' in d for t in tasks for _, _, d in t['intended']), 'string,',
      sum('returns None' in d for t in tasks for _, _, d in t['intended']), 'guard')
for a in ('diff', 'diff+ddiff', 'ddiff+code'):
    L = [len(t['prompts'][a]) // 4 for t in tasks]
    print(f'{a:11s} prompt ~tokens: median {st.median(L):.0f}')
