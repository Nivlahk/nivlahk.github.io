"""Two ways to turn a Vertex program into WGSL-shaped structured code.

1. direct_lower: straight from the Vertex text, one pass, no graph analysis. Valid when every
   jump lands on the head or exit join of a loop it is inside (scoped jumps).
2. general_structure: from the bare control-flow graph, the way a compiler must when nothing
   is declared: dominators, loop detection, and node splitting (copying) for irreducible graphs,
   then the dominator-tree algorithm of Ramsey, "Beyond Relooper" (ICFP 2022).

Both produce the same labelled structured AST:
  ('act', stmt) ('visit', orig) ('if', cond, then, else) ('loop', label, body)
  ('break', label) ('continue', label) ('end',)
A loop's body that falls off its end leaves the loop (so a one-shot 'loop' is a block).
delabel() then rewrites multi-level break/continue into an unwind flag, since WGSL has
no labelled break. Interpreting and emitting both work on the delabelled form.
"""
import itertools, copy
import vx

_lab = itertools.count()


# ------------------------------------------------------------------ 1. direct lowering
def direct_lower(prog, g, counted):
    cset = set(counted)

    def vis(nid):
        o = g.n[nid]['orig'] if nid in g.n else None
        return [('visit', o)] if o in cset else []

    def low(stmts, loops):
        out = []
        for s in stmts:
            k = s['k']
            out += vis(s['_entry'])
            if k == 'act':
                out.append(('act', s))
            elif k == 'if':
                out.append(('if', s['cond'], low(s['then'], loops), low(s['else'], loops)))
            elif k == 'while':
                L = next(_lab)
                body = [('if', s['cond'], [], [('break', L)])] + low(s['body'], loops + [(s, L)]) + [('continue', L)]
                # the head join's visit is the entry visit at the top of every pass
                out.pop() if vis(s['_entry']) else None
                out.append(('loop', L, vis(s['_entry']) + body))
                out += vis(s['_X'])
            elif k == 'goto':
                t = s['t']
                for w, L in loops:
                    if w['jh'] == t:
                        out.append(('continue', L)); break
                    if w['jx'] == t:
                        out.append(('break', L)); break
                else:
                    raise ValueError('jump is not scoped')
            elif k == 'node':
                raise ValueError('explicit node not supported by direct lowering')
        return out

    body = low(prog, [])
    return body + vis(g.end) + [('end',)]


# ------------------------------------------------------------------ graph analysis
def rpo_order(g):
    seen, order = set(), []
    def dfs(x):
        seen.add(x)
        for y in g.n[x]['succ']:
            if y not in seen:
                dfs(y)
        order.append(x)
    import sys
    sys.setrecursionlimit(100000)
    dfs(g.start)
    order.reverse()
    return order


def dominators(g, order):
    idx = {x: i for i, x in enumerate(order)}
    pr = vx.preds(g)
    idom = {g.start: g.start}
    changed = True
    while changed:
        changed = False
        for x in order[1:]:
            ps = [p for p in pr[x] if p in idom]
            new = ps[0]
            for p in ps[1:]:
                a, b = p, new
                while a != b:
                    while idx[a] > idx[b]: a = idom[a]
                    while idx[b] > idx[a]: b = idom[b]
                new = a
            if idom.get(x) != new:
                idom[x] = new; changed = True
    return idom


def dominates(idom, a, b):
    while True:
        if b == a:
            return True
        if idom[b] == b:
            return False
        b = idom[b]


def is_reducible(g):
    order = rpo_order(g)
    idx = {x: i for i, x in enumerate(order)}
    idom = dominators(g, order)
    for x in order:
        for y in g.n[x]['succ']:
            if idx[y] <= idx[x] and not dominates(idom, y, x):
                return False
    return True


def sccs(nodes, succ):
    index, low, on, st, res, c = {}, {}, set(), [], [], [0]
    import sys
    def strong(v):
        index[v] = low[v] = c[0]; c[0] += 1; st.append(v); on.add(v)
        for w in succ(v):
            if w not in nodes:
                continue
            if w not in index:
                strong(w); low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = st.pop(); on.discard(w); comp.append(w)
                if w == v:
                    break
            res.append(comp)
    for v in nodes:
        if v not in index:
            strong(v)
    return res


def split_until_reducible(g, cap):
    """Controlled node splitting. Returns number of copies made, or None if the graph
    grew past `cap` real nodes."""
    copies = 0
    while not is_reducible(g):
        order = rpo_order(g)
        idx = {x: i for i, x in enumerate(order)}
        pr = vx.preds(g)
        found = find_multi_entry(g, set(g.n), pr, idx)
        assert found, 'irreducible but no multi-entry region found'
        S, entries = found

        def region(e, h):
            # nodes of S reachable from e without passing through h
            R, st = set(), [e]
            while st:
                x = st.pop()
                if x in R or x == h or x not in S:
                    continue
                R.add(x); st.extend(g.n[x]['succ'])
            return R

        # keep as header the entry that makes the other entries' regions smallest
        best = min(entries, key=lambda h: (sum(len(region(e, h)) for e in entries if e != h), idx[h]))
        for e in entries:
            if e == best:
                continue
            R = region(e, best)
            m = {}
            for x in R:
                m[x] = g.next_id; g.next_id += 1
            for x in R:
                nd = g.n[x]
                g.n[m[x]] = {'kind': nd['kind'], 'data': nd['data'], 'orig': nd['orig'],
                             'succ': [m.get(y, y) for y in nd['succ']]}
            for p in [p for p in pr[e] if p not in S]:
                g.n[p]['succ'] = [m[e] if y == e else y for y in g.n[p]['succ']]
            copies += len(R)
            pr = vx.preds(g)
        vx.prune(g)
        if vx.real_size(g) > cap:
            return None
    return copies


def find_multi_entry(g, nodes, pr, idx):
    for comp in sccs(nodes, lambda v: g.n[v]['succ']):
        S = set(comp)
        if len(S) == 1:
            v = comp[0]
            if v not in g.n[v]['succ']:
                continue
        entries = [v for v in S if any(p not in S for p in pr[v])]
        if len(entries) > 1:
            return S, entries
        h = entries[0] if entries else min(S, key=lambda v: idx[v])
        inner = find_multi_entry(g, S - {h}, pr, idx)
        if inner:
            return inner
    return None


# ------------------------------------------------------------------ 2. general structurer
def general_structure(g, counted):
    """g must be reducible. Ramsey's dominator-tree algorithm."""
    cset = set(counted)
    order = rpo_order(g)
    idx = {x: i for i, x in enumerate(order)}
    idom = dominators(g, order)
    pr = vx.preds(g)
    children = {x: [] for x in g.n}
    for x in order[1:]:
        children[idom[x]].append(x)
    is_loop = {x: any(idx[p] >= idx[x] for p in pr[x]) for x in g.n}
    fwd_in = {x: sum(1 for p in pr[x] if idx[p] < idx[x]) for x in g.n}
    is_merge = {x: fwd_in[x] >= 2 for x in g.n}

    def do_tree(x, ctx):
        ys = sorted([c for c in children[x] if is_merge[c]], key=lambda c: -idx[c])
        if is_loop[x]:
            L = next(_lab)
            return [('loop', L, node_within(x, ys, [('loop', x, L)] + ctx))]
        return node_within(x, ys, ctx)

    def node_within(x, ys, ctx):
        if ys:
            y, rest = ys[0], ys[1:]
            L = next(_lab)
            return [('loop', L, node_within(x, rest, [('block', y, L)] + ctx))] + do_tree(y, ctx)
        nd = g.n[x]
        code = [('visit', nd['orig'])] if nd['orig'] in cset else []
        k = nd['kind']
        if k == 'end':
            return code + [('end',)]
        if k == 'act':
            return code + [('act', nd['data'])] + do_branch(x, nd['succ'][0], ctx)
        if k == 'branch':
            t, f = nd['succ']
            return code + [('if', nd['data'], do_branch(x, t, ctx), do_branch(x, f, ctx))]
        return code + do_branch(x, nd['succ'][0], ctx)

    def do_branch(src, tgt, ctx):
        if idx[tgt] <= idx[src]:
            for kind, n, L in ctx:
                if kind == 'loop' and n == tgt:
                    return [('continue', L)]
            raise AssertionError('no loop frame')
        if is_merge[tgt]:
            for kind, n, L in ctx:
                if kind == 'block' and n == tgt:
                    return [('break', L)]
            raise AssertionError('no block frame')
        return do_tree(tgt, ctx)

    return do_tree(g.start, [])


# ------------------------------------------------------------------ delabel (WGSL has no labelled break)
def delabel(ast):
    """Multi-level break/continue -> set unwind depth + kind, break; checks after crossed loops.
    Returns (ast, stats)."""
    stats = {'multilevel': 0, 'checks': 0}
    needs = set()

    def scan(stmts, stack):
        for s in stmts:
            if s[0] == 'loop':
                scan(s[2], [s[1]] + stack)
            elif s[0] == 'if':
                scan(s[2], stack); scan(s[3], stack)
            elif s[0] in ('break', 'continue'):
                d = stack.index(s[1])
                if d > 0:
                    needs.update(stack[:d])

    def rw(stmts, stack):
        out = []
        for s in stmts:
            if s[0] == 'loop':
                out.append(('wloop', rw(s[2], [s[1]] + stack)))
                if s[1] in needs:
                    out.append(('unwind_check',)); stats['checks'] += 1
            elif s[0] == 'if':
                out.append(('if', s[1], rw(s[2], stack), rw(s[3], stack)))
            elif s[0] in ('break', 'continue'):
                d = stack.index(s[1])
                if d == 0:
                    out.append((s[0],))
                else:
                    stats['multilevel'] += 1
                    out.append(('set_unwind', d, 1 if s[0] == 'continue' else 0))
                    out.append(('break',))
            else:
                out.append(s)
        return out

    scan(ast, [])
    return rw(ast, []), stats


def size(ast):
    n = 0
    for s in ast:
        n += 1
        if s[0] == 'wloop':
            n += size(s[1])
        elif s[0] == 'if':
            n += size(s[2]) + size(s[3])
    return n


# ------------------------------------------------------------------ interpreter for the delabelled form
class _Brk(Exception): pass
class _Cont(Exception): pass
class _Ret(Exception): pass


def run_struct(ast, counted, inputs):
    st = {'v': list(inputs), 'h': 0, 'jc': {}, 'unw': 0, 'uk': 0, 'halt': 0, 'steps': 0}

    def ex(stmts):
        for s in stmts:
            st['steps'] += 1
            assert st['steps'] < 10 ** 6
            k = s[0]
            if k == 'act':
                st['h'] = vx.do_act(s[1], st['v'], st['h'])
            elif k == 'visit':
                o = s[1]
                st['jc'][o] = st['jc'].get(o, 0) + 1
                if st['jc'][o] > vx.LIMIT:
                    st['halt'] = 1; raise _Ret
            elif k == 'if':
                ex(s[2] if vx.eval_cond(s[1], st['v']) else s[3])
            elif k == 'wloop':
                while True:
                    try:
                        ex(s[1])
                        break
                    except _Brk:
                        break
                    except _Cont:
                        continue
            elif k == 'break':
                raise _Brk
            elif k == 'continue':
                raise _Cont
            elif k == 'set_unwind':
                st['unw'], st['uk'] = s[1], s[2]
            elif k == 'unwind_check':
                if st['unw'] > 0:
                    st['unw'] -= 1
                    if st['unw'] == 0 and st['uk'] == 1:
                        raise _Cont
                    raise _Brk
            elif k == 'end':
                raise _Ret
    try:
        ex(ast)
    except _Ret:
        pass
    return (tuple(st['v']), st['h'], st['halt'])


# ------------------------------------------------------------------ WGSL
def wgsl(ast, counted):
    cidx = {o: i for i, o in enumerate(counted)}
    nj = max(1, len(counted))

    def c(cd):
        k, x, a, b = cd
        return f'v[{x}] < {a}' if k == 'lt' else f'v[{x}] % {a} == {b}'

    lines = []
    def em(stmts, d):
        p = '    ' * d
        for s in stmts:
            k = s[0]
            if k == 'act':
                a = s[1]
                lines.append(f"{p}v[{a['a']}] = (v[{a['s']}] * {a['c1']} + {a['c2']}) % 97;")
                lines.append(f"{p}h = (h * 31 + v[{a['a']}]) % 1000003;")
            elif k == 'visit':
                i = cidx[s[1]]
                lines.append(f'{p}jc[{i}] += 1;')
                lines.append(f'{p}if (jc[{i}] > {vx.LIMIT}) {{ finish(1); return; }}')
            elif k == 'if':
                lines.append(f'{p}if ({c(s[1])}) {{')
                em(s[2], d + 1)
                if s[3]:
                    lines.append(f'{p}}} else {{')
                    em(s[3], d + 1)
                lines.append(f'{p}}}')
            elif k == 'wloop':
                lines.append(f'{p}loop {{')
                em(s[1], d + 1)
                lines.append(f'{p}    break;')
                lines.append(f'{p}}}')
            elif k == 'break':
                lines.append(f'{p}break;')
            elif k == 'continue':
                lines.append(f'{p}continue;')
            elif k == 'set_unwind':
                lines.append(f'{p}unw = {s[1]}; ukind = {s[2]};')
            elif k == 'unwind_check':
                lines.append(f'{p}if (unw > 0) {{ unw -= 1; if (unw == 0 && ukind == 1) {{ continue; }} break; }}')
            elif k == 'end':
                lines.append(f'{p}finish(0); return;')
    em(ast, 1)
    head = f"""@group(0) @binding(0) var<storage, read_write> io: array<i32, 8>;
var<private> v: array<i32, 4>;
var<private> h: i32;
var<private> jc: array<i32, {nj}>;
var<private> unw: i32;
var<private> ukind: i32;

fn finish(halted: i32) {{
    io[0] = v[0]; io[1] = v[1]; io[2] = v[2]; io[3] = v[3];
    io[4] = h; io[5] = halted; io[6] = 1;
}}

@compute @workgroup_size(1)
fn main() {{
    v[0] = io[0]; v[1] = io[1]; v[2] = io[2]; v[3] = io[3];
"""
    return head + '\n'.join(lines) + '\n    finish(0);\n}\n'
