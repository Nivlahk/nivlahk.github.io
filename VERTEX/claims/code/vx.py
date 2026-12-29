"""Vertex-style programs, their control-flow graphs, and a reference interpreter.

A program is a list of statements (dicts):
  act   : v[a] = (v[s] * c1 + c2) % 97          (a process node)
  if    : cond, then, else                        (a branch; its merge is a join)
  while : cond, body                              (join at head, branch, arrow back, join at exit)
  node  : an explicit join you write
  goto  : jump to a join, by identity (printed as next/jump)
Joins are numbered in file order: while head, while exit, explicit node.

Termination: every node with more than one arrow in (every join) carries a visit counter;
visiting it more than LIMIT times halts the program. Every cycle passes through such a node,
so every program terminates, and both structurers must reproduce exactly when it halts.
"""
import random

NV = 4          # variables v0..v3
LIMIT = 6       # visits allowed per join
MOD = 97
HMOD = 1000003


# ------------------------------------------------------------------ generator
def rand_cond(r):
    x = r.randrange(NV)
    if r.random() < 0.5:
        return ('lt', x, r.randrange(20, 80), 0)
    m = r.choice([2, 3, 5])
    return ('mod', x, m, r.randrange(m))


def rand_act(r):
    return {'k': 'act', 'a': r.randrange(NV), 's': r.randrange(NV),
            'c1': r.randrange(1, MOD), 'c2': r.randrange(MOD)}


WIDTH = [3]

def gen_block(r, depth, mode, budget):
    out = []
    n = r.randint(1, WIDTH[0] if depth else WIDTH[0] + 1)
    for _ in range(n):
        if budget[0] <= 0:
            break
        p = r.random()
        if depth < 3 and p < 0.22:
            budget[0] -= 2
            out.append({'k': 'while', 'cond': rand_cond(r), 'body': gen_block(r, depth + 1, mode, budget)})
        elif depth < 3 and p < 0.42:
            budget[0] -= 2
            out.append({'k': 'if', 'cond': rand_cond(r),
                        'then': gen_block(r, depth + 1, mode, budget),
                        'else': gen_block(r, depth + 1, mode, budget) if r.random() < 0.5 else []})
        elif mode == 'any' and p < 0.50:
            out.append({'k': 'node'})
        elif p < 0.64:
            budget[0] -= 2
            out.append({'k': 'slot', 'cond': rand_cond(r), 'pre': rand_act(r)})
        else:
            budget[0] -= 1
            out.append(rand_act(r))
    return out


def number_joins(stmts, joins):
    """Assign join ids in file order. joins: list of (kind, stmt)."""
    for s in stmts:
        if s['k'] == 'while':
            s['jh'] = len(joins); joins.append(('head', s))
            number_joins(s['body'], joins)
            s['jx'] = len(joins); joins.append(('exit', s))
        elif s['k'] == 'if':
            number_joins(s['then'], joins); number_joins(s['else'], joins)
        elif s['k'] == 'node':
            s['jid'] = len(joins); joins.append(('node', s))


def fill_slots(stmts, r, mode, njoins, enclosing):
    """Each slot becomes `if cond: act; goto J`. Scoped: J is the head or exit join of an
    enclosing while. Any-join: J is any join in the file."""
    out = []
    for s in stmts:
        if s['k'] == 'while':
            s['body'] = fill_slots(s['body'], r, mode, njoins, enclosing + [s])
            out.append(s)
        elif s['k'] == 'if':
            s['then'] = fill_slots(s['then'], r, mode, njoins, enclosing)
            s['else'] = fill_slots(s['else'], r, mode, njoins, enclosing)
            out.append(s)
        elif s['k'] == 'slot':
            if mode == 'scoped':
                cands = [w['jh'] for w in enclosing] + [w['jx'] for w in enclosing]
            else:
                cands = list(range(njoins))
            if cands:
                out.append({'k': 'if', 'cond': s['cond'], 'then': [s['pre'], {'k': 'goto', 't': r.choice(cands)}], 'else': []})
            else:
                out.append({'k': 'if', 'cond': s['cond'], 'then': [s['pre']], 'else': []})
        else:
            out.append(s)
    return out


def generate(seed, mode, lo=10, hi=26):
    r = random.Random(seed)
    while True:
        budget = [r.randint(lo, hi)]
        prog = gen_block(r, 0, mode, budget)
        joins = []
        number_joins(prog, joins)
        prog = fill_slots(prog, r, mode, len(joins), [])
        if any_goto(prog):
            return prog, len(joins)


def any_goto(stmts):
    for s in stmts:
        if s['k'] == 'goto':
            return True
        if s['k'] == 'while' and any_goto(s['body']):
            return True
        if s['k'] == 'if' and (any_goto(s['then']) or any_goto(s['else'])):
            return True
    return False


# ------------------------------------------------------------------ printing
def cond_text(c):
    k, x, a, b = c
    return f'v{x} < {a}' if k == 'lt' else f'v{x} % {a} is {b}'


def to_text(stmts, ind=0, out=None, pos=None):
    """Vertex-style text. Jumps print as next/jump with a count along the join list."""
    if out is None:
        out, pos = [], [0]
    p = '    ' * ind
    for s in stmts:
        k = s['k']
        if k == 'act':
            out.append(f"{p}make v{s['a']} (v{s['s']} * {s['c1']} + {s['c2']}) mod 97")
        elif k == 'if':
            out.append(f"{p}if {cond_text(s['cond'])}")
            to_text(s['then'], ind + 1, out, pos)
            if s['else']:
                out.append(f'{p}else')
                to_text(s['else'], ind + 1, out, pos)
        elif k == 'while':
            out.append(f"{p}while {cond_text(s['cond'])}        # J{s['jh']}")
            pos[0] = s['jh'] + 1
            to_text(s['body'], ind + 1, out, pos)
            out.append(f"{p}                          # J{s['jx']} (loop exit)")
            pos[0] = s['jx'] + 1
        elif k == 'node':
            out.append(f"{p}node                      # J{s['jid']}")
            pos[0] = s['jid'] + 1
        elif k == 'goto':
            out.append(f"{p}{'next' if s['t'] >= pos[0] else 'jump'} → J{s['t']}")
    return out


# ------------------------------------------------------------------ CFG
class CFG:
    def __init__(self):
        self.n = {}      # id -> dict(kind, data, succ, orig)
        self.next_id = 0

    def add(self, kind, data=None, succ=None):
        i = self.next_id; self.next_id += 1
        self.n[i] = {'kind': kind, 'data': data, 'succ': list(succ or []), 'orig': i}
        return i


def build_cfg(prog):
    g = CFG()
    end = g.add('end')
    joinnode = {}
    pending = []          # goto nodes whose target is resolved later

    def lower(stmts, cont):
        for s in reversed(stmts):
            k = s['k']
            if k == 'act':
                cont = g.add('act', s, [cont])
            elif k == 'if':
                t = lower(s['then'], cont)
                e = lower(s['else'], cont)
                cont = g.add('branch', s['cond'], [t, e])
            elif k == 'while':
                X = g.add('nop', ('exit', s['jx']), [cont]); joinnode[s['jx']] = X
                H = g.add('nop', ('head', s['jh']), []); joinnode[s['jh']] = H
                b = lower(s['body'], H)
                B = g.add('branch', s['cond'], [b, X])
                g.n[H]['succ'] = [B]
                s['_X'] = X
                cont = H
            elif k == 'node':
                J = g.add('nop', ('node', s['jid']), [cont]); joinnode[s['jid']] = J
                cont = J
            elif k == 'goto':
                G = g.add('nop', ('goto', s['t']), [])
                pending.append((G, s['t']))
                cont = G
            s['_entry'] = cont
        return cont

    entry = lower(prog, end)
    for G, t in pending:
        g.n[G]['succ'] = [joinnode[t]]
    g.start = g.add('nop', ('start',), [entry])
    g.end = end
    prune(g)
    return g


def prune(g):
    seen, st = set(), [g.start]
    while st:
        x = st.pop()
        if x in seen:
            continue
        seen.add(x); st.extend(g.n[x]['succ'])
    for x in list(g.n):
        if x not in seen:
            del g.n[x]


def preds(g):
    p = {x: [] for x in g.n}
    for x, nd in g.n.items():
        for y in nd['succ']:
            p[y].append(x)
    return p


def counted_nodes(g):
    """Original node ids with more than one arrow in: the joins that carry counters."""
    p = preds(g)
    return sorted(x for x in g.n if len(p[x]) >= 2)


def real_size(g):
    return sum(1 for nd in g.n.values() if nd['kind'] in ('act', 'branch'))


# ------------------------------------------------------------------ semantics
def eval_cond(c, v):
    k, x, a, b = c
    return v[x] < a if k == 'lt' else v[x] % a == b


def do_act(s, v, h):
    v[s['a']] = (v[s['s']] * s['c1'] + s['c2']) % MOD
    return (h * 31 + v[s['a']]) % HMOD


def run_cfg(g, counted, inputs):
    v = list(inputs); h = 0; jc = {}
    cset = set(counted)
    x = g.start; steps = 0
    while True:
        steps += 1
        assert steps < 10 ** 6
        nd = g.n[x]
        o = nd['orig']
        if o in cset:
            jc[o] = jc.get(o, 0) + 1
            if jc[o] > LIMIT:
                return (tuple(v), h, 1)
        k = nd['kind']
        if k == 'end':
            return (tuple(v), h, 0)
        if k == 'act':
            h = do_act(nd['data'], v, h); x = nd['succ'][0]
        elif k == 'branch':
            x = nd['succ'][0] if eval_cond(nd['data'], v) else nd['succ'][1]
        else:
            x = nd['succ'][0]
