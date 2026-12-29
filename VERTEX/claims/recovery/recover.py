"""Recover branches and joins from compiled x86-64 code, and write them as Vertex text.

    python3 recover.py BINARY FUNCTION

Steps
  1. Disassemble from the function's entry, following every arrow (capstone).
  2. Track what each register and stack slot holds, to a fixed point. At an indirect jump or call, use that to find the
     table it reads and how far the index can go. If the set of targets isn't fixed in the file, raise Declined: no guess.
  3. Write the graph as Vertex text. Every block with more than one arrow in is a `node` (a join), every conditional
     jump or jump table is an `if` chain (a branch), and `next N` / `jump N` count joins in file order.

Calls to other functions are left as ordinary process lines.
"""
import struct, sys
from bisect import bisect_right
from elftools.elf.elffile import ELFFile
import capstone as C
from capstone import x86 as X


class Declined(Exception):
    pass


M64 = (1 << 64) - 1
SUB = {}
for full, names in {'rax': 'eax ax al', 'rbx': 'ebx bx bl', 'rcx': 'ecx cx cl', 'rdx': 'edx dx dl', 'rsi': 'esi si sil',
                    'rdi': 'edi di dil', 'rbp': 'ebp bp bpl', 'rsp': 'esp sp spl'}.items():
    SUB[full] = (full, 8)
    for n, w in zip(names.split(), (4, 2, 1)): SUB[n] = (full, w)
for r in 'abcd': SUB[r + 'h'] = ('r' + r + 'x', 0)
for i in range(8, 16):
    for suf, w in (('', 8), ('d', 4), ('w', 2), ('b', 1)): SUB[f'r{i}{suf}'] = (f'r{i}', w)
CALLER_SAVED = 'rax rcx rdx rsi rdi r8 r9 r10 r11'.split()
CC = {'ja': 'a', 'jae': 'ae', 'jb': 'b', 'jbe': 'be'}
MAX_TABLE = 4096


class Image:
    def __init__(self, path):
        self.path = path
        self.elf = ELFFile(open(path, 'rb'))
        self.segs = [(s['p_vaddr'], s['p_memsz'], s.data(), s['p_flags']) for s in self.elf.iter_segments() if s['p_type'] == 'PT_LOAD']
        self.sections = [(s['sh_addr'], s['sh_size'], s.name) for s in self.elf.iter_sections() if s['sh_addr']]
        self.sym, self.funcs, self.objs = {}, [], []
        for s in self.elf.get_section_by_name('.symtab').iter_symbols():
            t, a, n = s['st_info']['type'], s['st_value'], s['st_size']
            if t == 'STT_FUNC' and a: self.sym.setdefault(s.name, a); self.funcs.append((a, n, s.name))
            elif t == 'STT_OBJECT' and a: self.sym.setdefault(s.name, a); self.objs.append((a, n, s.name))
        self.funcs.sort(); self.objs.sort()
        self.md = C.Cs(C.CS_ARCH_X86, C.CS_MODE_64); self.md.detail = True

    def read(self, a, n):
        for v, m, d, _ in self.segs:
            if v <= a and a + n <= v + m: return (d + b'\0' * (m - len(d)))[a - v:a - v + n] if a - v + n > len(d) else d[a - v:a - v + n]
        raise Declined(f'address {a:#x} is not in the file')

    def int(self, a, n, signed=False): return int.from_bytes(self.read(a, n), 'little', signed=signed)

    def fixed(self, a):
        """Is this address in memory the program can't write (or that is made read-only after loading)?"""
        return any(v <= a < v + n and (name.startswith('.rodata') or name.startswith('.data.rel.ro')) for v, n, name in self.sections)

    def symbol_room(self, a):
        """Bytes left in the data object that holds this address, if the symbol table names one."""
        i = bisect_right(self.objs, (a, 1 << 62, ''))
        for v, n, _ in reversed(self.objs[max(0, i - 4):i]):
            if v <= a < v + n: return v + n - a
        return None

    def is_func(self, a): 
        i = bisect_right(self.funcs, (a, 1 << 62, '')) - 1
        return i >= 0 and self.funcs[i][0] == a

    def func_name(self, a): return next((n for v, _, n in self.funcs if v == a), f'{a:#x}')

    def vtables(self): return [(a, n) for a, n, name in self.objs if name.startswith('_ZTV')]


# ---- symbolic values: ('k', n) constant, ('sym', ...) unknown, ('+', x, n), ('*', x, n), ('add', x, y), ('z', bytes, x), ('s', bytes, x), ('ld', bytes, addr)
def add(x, y):
    if x[0] == 'k' and y[0] == 'k': return ('k', (x[1] + y[1]) & M64)
    if x[0] == 'k': x, y = y, x
    if y[0] == 'k':
        if y[1] == 0: return x
        if x[0] == '+': return add(x[1], ('k', (x[2] + y[1]) & M64))
        return ('+', x, y[1])
    if x[0] == '+': return add(add(x[1], y), ('k', x[2]))
    if y[0] == '+': return add(add(x, y[1]), ('k', y[2]))
    return ('add',) + tuple(sorted((x, y), key=repr))


def mul(x, n):
    if n == 1: return x
    if x[0] == 'k': return ('k', x[1] * n & M64)
    if x[0] == '*': return mul(x[1], x[2] * n)
    return ('*', x, n)


def zx(w, x):
    if w >= 8: return x
    if x[0] == 'k': return ('k', x[1] & ((1 << 8 * w) - 1))
    if x[0] == 'z' and x[1] <= w: return x
    if x[0] == 'ld' and x[1] <= w: return x
    if x[0] in 'zs' and x[1] >= w: return zx(w, x[2])
    return ('z', w, x)


def sx(w, x):
    if w >= 8: return x
    if x[0] == 'k':
        v = x[1] & ((1 << 8 * w) - 1); return ('k', (v - (1 << 8 * w) if v >> (8 * w - 1) else v) & M64)
    return ('s', w, zx(w, x))


class State:
    __slots__ = ('r', 'm', 'b', 'cmp')
    def __init__(self, r, m, b, cmp=None): self.r, self.m, self.b, self.cmp = r, m, b, cmp
    def copy(self): return State(dict(self.r), dict(self.m), dict(self.b), self.cmp)


class Recover:
    def __init__(self, img, name):
        self.img, self.name = img, name
        self.entry = img.sym[name]
        self.lo = self.entry; self.hi = self.entry + next(n for a, n, s in img.funcs if a == self.entry)
        # compilers may split cold paths into name.cold
        self.ranges = [(self.lo, self.hi)] + [(a, a + n) for a, n, s in img.funcs if s.startswith(name + '.cold')]
        self.insn, self.targets, self.fresh = {}, {}, 0
        self.indirect = {}            # address of indirect jump/call -> sorted target list
        self.escapes = False
        self.solve()

    def inside(self, a): return any(l <= a < h for l, h in self.ranges)

    def at(self, a):
        if a not in self.insn:
            if not self.inside(a): raise Declined(f'control leaves the function at {a:#x}')
            self.insn[a] = next(self.img.md.disasm(self.img.read(a, min(15, max(1, next(h for l, h in self.ranges if l <= a < h) - a))), a))
        return self.insn[a]

    # ---- one instruction
    def sym(self, *k): return ('sym',) + k

    def get(self, s, reg, a):
        full, w = SUB.get(reg, (None, 0))
        if not full or not w: return self.sym('r', a, reg)
        return zx(w, s.r[full])

    def ea(self, s, i, m):
        if m.segment: return self.sym('seg', i.address)
        e = ('k', m.disp & M64)
        if m.base:
            n = i.reg_name(m.base)
            e = add(e, ('k', i.address + i.size) if n == 'rip' else self.get(s, n, i.address))
        if m.index: e = add(e, mul(self.get(s, i.reg_name(m.index), i.address), m.scale))
        return e

    def is_stack(self, e): return e == ('sym', 'rsp0') or (e[0] == '+' and e[1] == ('sym', 'rsp0'))

    def load(self, s, e, w):
        if self.is_stack(e):
            if (e, w) in s.m: return s.m[(e, w)]
            if w < 8:
                for ww in (8, 4, 2):
                    if ww > w and (e, ww) in s.m: return zx(w, s.m[(e, ww)])
            v = self.sym('stk', e, w); s.m[(e, w)] = v
            return zx(w, v) if w < 8 else v
        return ('ld', w, e)

    def store(self, s, e, w, v):
        if not self.is_stack(e):
            if self.escapes: s.m = {}
            return
        o = 0 if e[0] == 'sym' else (e[2] - (1 << 64) if e[2] >> 63 else e[2])
        for (e2, w2) in list(s.m):
            o2 = 0 if e2[0] == 'sym' else (e2[2] - (1 << 64) if e2[2] >> 63 else e2[2])
            if o2 < o + w and o < o2 + w2: del s.m[(e2, w2)]
        s.m[(e, w)] = zx(w, v)

    def val(self, s, i, op):
        if op.type == X.X86_OP_REG: return self.get(s, i.reg_name(op.reg), i.address)
        if op.type == X.X86_OP_IMM: return ('k', op.imm & ((1 << 8 * op.size) - 1))
        return self.load(s, self.ea(s, i, op.mem), op.size)

    def put(self, s, i, op, v):
        if op.type == X.X86_OP_MEM: self.store(s, self.ea(s, i, op.mem), op.size, v); return
        full, w = SUB.get(i.reg_name(op.reg), (None, 0))
        if not full: return
        if w >= 4: s.r[full] = zx(w, v)
        else: s.r[full] = self.sym('part', i.address, full)

    def step(self, s, i):
        m, ops = i.mnemonic.split()[-1], i.operands
        flags = None
        if m in ('mov', 'movabs') and len(ops) == 2: self.put(s, i, ops[0], self.val(s, i, ops[1])); flags = s.cmp
        elif m in ('movzx',): self.put(s, i, ops[0], zx(ops[1].size, self.val(s, i, ops[1]))); flags = s.cmp
        elif m in ('movsx', 'movsxd'): self.put(s, i, ops[0], sx(ops[1].size, self.val(s, i, ops[1]))); flags = s.cmp
        elif m == 'cdqe': s.r['rax'] = sx(4, s.r['rax']); flags = s.cmp
        elif m == 'lea':
            e = self.ea(s, i, ops[1].mem)
            if self.is_stack(e) and i.reg_name(ops[0].reg) not in ('rsp', 'rbp'): self.escapes = True
            self.put(s, i, ops[0], e); flags = s.cmp
        elif m in ('add', 'sub', 'inc', 'dec'):
            a = self.val(s, i, ops[0])
            b = ('k', 1) if m in ('inc', 'dec') else self.val(s, i, ops[1])
            if m in ('sub', 'dec'):
                if m == 'sub': flags = (a, b, ops[0].size)
                b = ('k', -b[1] & M64) if b[0] == 'k' else self.sym('neg', i.address)
            elif b[0] == 'k' and ops[-1].type == X.X86_OP_IMM: b = ('k', ops[1].imm & M64) if m == 'add' else b
            self.put(s, i, ops[0], add(a, b))
        elif m == 'shl' and len(ops) == 2 and ops[1].type == X.X86_OP_IMM: self.put(s, i, ops[0], mul(self.val(s, i, ops[0]), 1 << (ops[1].imm & 63)))
        elif m == 'and' and ops[1].type == X.X86_OP_IMM and ops[1].imm >= 0:
            v = self.sym('and', i.address); s.b = {k: n for k, n in s.b.items() if 'and' not in k or i.address not in k}
            self.put(s, i, ops[0], v); s.b[v] = ops[1].imm
            if ops[0].type == X.X86_OP_REG:
                full, w = SUB[i.reg_name(ops[0].reg)]
                if w >= 4: s.r[full] = v
        elif m == 'xor' and ops[0].type == ops[1].type == X.X86_OP_REG and ops[0].reg == ops[1].reg: self.put(s, i, ops[0], ('k', 0))
        elif m == 'cmp': flags = (self.val(s, i, ops[0]), self.val(s, i, ops[1]), ops[0].size)
        elif m == 'push':
            v = self.val(s, i, ops[0]); s.r['rsp'] = add(s.r['rsp'], ('k', -8 & M64)); self.store(s, s.r['rsp'], 8, v)
        elif m == 'pop': v = self.load(s, s.r['rsp'], 8); s.r['rsp'] = add(s.r['rsp'], ('k', 8)); self.put(s, i, ops[0], v)
        elif m == 'leave': s.r['rsp'] = s.r['rbp']; s.r['rbp'] = self.load(s, s.r['rsp'], 8); s.r['rsp'] = add(s.r['rsp'], ('k', 8))
        elif m == 'call':
            for r in CALLER_SAVED: s.r[r] = self.sym('call', i.address, r)
            if self.escapes: s.m = {}
        elif m in ('nop', 'endbr64', 'test') or m.startswith('j'): flags = s.cmp if m != 'test' else None
        else:
            _, wr = i.regs_access()
            for r in wr:
                full = SUB.get(i.reg_name(r), (None,))[0]
                if full: s.r[full] = self.sym('i', i.address, full)
            for op in ops:
                if op.type == X.X86_OP_MEM and op.access & C.CS_AC_WRITE: self.store(s, self.ea(s, i, op.mem), op.size, self.sym('st', i.address))
        s.cmp = flags

    # ---- bounds learned from a comparison
    def learn(self, s, cc):
        if not s.cmp: return
        x, y, w = s.cmp
        if y[0] != 'k': return
        n = y[1] & ((1 << 8 * w) - 1)
        lim = {'be': n, 'b': n - 1}.get(cc)
        if lim is not None and lim >= 0: k = zx(w, x); s.b[k] = min(lim, s.b.get(k, M64))

    def bound(self, s, e, seen=frozenset()):
        """Largest value e can have, None if unknown, -1 for "only itself" (a value carried unchanged round a loop)."""
        if e[0] == 'k': return e[1]
        cand = [s.b[e]] if e in s.b else []
        if e[0] == 'z':
            cand.append((1 << 8 * e[1]) - 1)
            if e[2] in s.b: cand.append(s.b[e[2]])
            b = self.bound(s, e[2], seen)
            if b is not None: cand.append(b)
        elif e[0] == 's':
            b = self.bound(s, e[2], seen)
            if b is not None and b < 1 << (8 * e[1] - 1): cand.append(b)
        elif e[0] == 'ld' and e[1] < 8: cand.append((1 << 8 * e[1]) - 1)
        elif e[0] == '*':
            b = self.bound(s, e[1], seen)
            if b is not None and b >= 0: cand.append(b * e[2])
        elif e[:2] == ('sym', 'phi'):
            if e in seen: return -1
            bs = [self.bound(o, x, seen | {e}) for o, x in self.incoming(e)]
            if None not in bs: cand.append(max(bs))
        return min(cand) if cand else None

    def incoming(self, e):
        _, _, t, k = e
        return [(o, o.r[k] if isinstance(k, str) else o.m[k]) for o in self.edges[t].values()]

    # ---- where can an indirect jump go?
    def table(self, s, addr, w):
        """addr = constant + index * stride. Returns the addresses the load can touch."""
        if addr[0] == 'k':
            if not self.img.fixed(addr[1]): raise Declined(f'the target is read from {addr[1]:#x}, which the program can write')
            return [addr[1]]
        if addr[0] != '+': raise Declined('the table address is only known at run time')
        base, idx = addr[2], addr[1]
        if idx[0] == 'add': raise Declined('the table address is only known at run time')
        idx, stride = (idx[1], idx[2]) if idx[0] == '*' else (idx, 1)
        if not self.img.fixed(base): raise Declined(f'the table at {base:#x} is in memory the program can write')
        n = self.bound(s, idx); room = self.img.symbol_room(base)
        lim = None if n is None else n + 1
        if room is not None: cap = (room - w) // stride + 1; lim = cap if lim is None else min(lim, cap)
        if lim is None or lim > MAX_TABLE: raise Declined('nothing in the code limits the index into the table')
        return [base + k * stride for k in range(lim)]

    def resolve(self, s, i):
        op = i.operands[0]
        e = self.val(s, i, op)
        out = self.targets_of(s, e)
        call = i.mnemonic.split()[-1] == 'call'
        for t in out:
            if not (self.img.is_func(t) or (not call and self.inside(t))): raise Declined(f'a table entry, {t:#x}, is not code')
        return sorted(set(out))

    def targets_of(self, s, e, seen=frozenset()):
        img = self.img
        if e[:2] == ('sym', 'phi'):                       # it arrives from several paths: every one must be known
            return [] if e in seen else [t for o, x in self.incoming(e) for t in self.targets_of(o, x, seen | {e})]
        if e[0] == 'k': return [e[1]]
        if e[0] == 'ld' and e[1] == 8:
            a = e[2]
            # a virtual call: load the object's vtable pointer, then a fixed slot of it
            v, off = (a[1], a[2]) if a[0] == '+' else (a, 0)
            if v[0] == 'ld' and v[1] == 8 and not (v[2][0] == 'k' and img.fixed(v[2][1])) and img.vtables():
                return [img.int(t + 16 + off, 8) for t, n in img.vtables() if 16 + off + 8 <= n]
            return [img.int(x, 8) for x in self.table(s, a, 8)]
        # offset tables: base + signed 32-bit entry
        base, x = (e[2], e[1]) if e[0] == '+' else (0, e)
        if x[0] in 'sz' and x[1] == 4 and x[2][0] == 'ld' and base:
            return [(base + img.int(t, 4, True)) & M64 for t in self.table(s, x[2][2], 4)]
        raise Declined('the target is only known at run time')

    # ---- names for values that a later write could change, or that belong to an earlier trip round a loop
    def expire(self, s, a, stale):
        """Give every sub-expression that `stale` picks a new name, and drop what was known about older ones."""
        old, now = ('sym', 'older', a), {}
        def has(e): return isinstance(e, tuple) and (e[:3] == ('sym', 'was', a) or any(has(x) for x in e[1:]))
        def f(e):
            if not isinstance(e, tuple): return e
            if e[0] == 'sym':
                if has(e): return old
                return ('sym', 'was', a, e) if stale(e) else e
            if e[0] == 'ld' and stale(e): return ('sym', 'was', a, e) if not has(e) else old
            return (e[0],) + tuple(f(x) for x in e[1:])
        def g(e): return now.setdefault(e, f(e))
        s.b = {g(k): n for k, n in s.b.items() if not has(k)}
        for k in s.r: s.r[k] = g(s.r[k])
        s.m = {k: g(v) for k, v in s.m.items()}
        if s.cmp: s.cmp = (g(s.cmp[0]), g(s.cmp[1]), s.cmp[2])

    # ---- fixed point over the graph, which grows as indirect jumps are resolved
    def join_edges(self, t):
        es = self.edges[t]
        if len(es) == 1 and not self.phi.get(t): return next(iter(es.values())).copy()
        ph = self.phi.setdefault(t, set()); first, *rest = es.values(); s = first.copy()
        for k in s.r:
            if k in ph or any(o.r[k] != s.r[k] for o in rest): ph.add(k); s.r[k] = ('sym', 'phi', t, k)
        for k in list(s.m):
            if any(k not in o.m for o in rest): del s.m[k]
            elif k in ph or any(o.m[k] != s.m[k] for o in rest): ph.add(k); s.m[k] = ('sym', 'phi', t, k)
        s.b = {k: max([n] + [o.b[k] for o in rest]) for k, n in s.b.items() if all(k in o.b for o in rest) and not self.mentions(k, t)}
        if any(o.cmp != s.cmp for o in rest): s.cmp = None
        return s

    def mentions(self, e, t): return isinstance(e, tuple) and (e[:3] == ('sym', 'phi', t) or any(self.mentions(x, t) for x in e[1:]))

    def solve(self):
        regs = [r for r, (f, w) in SUB.items() if w == 8]
        init = State({r: ('sym', 'arg', r) for r in regs}, {}, {}); init.r['rsp'] = ('sym', 'rsp0')
        self.edges, self.phi, self.succ, self.state = {self.entry: {None: init}}, {}, {}, {}
        work, steps = [self.entry], 0
        while work:
            steps += 1
            if steps > 100000: raise Declined('analysis did not settle')
            a = work.pop(0); s = self.join_edges(a); sig = (s.r, s.m, s.b, s.cmp)
            i = self.at(a); m = i.mnemonic.split()[-1]
            # an indirect jump can learn more targets when a new path reaches an earlier block, so it is always redone
            if self.state.get(a) == sig and not (m in ('jmp', 'call') and i.operands[0].type != X.X86_OP_IMM): continue
            self.state[a] = (dict(s.r), dict(s.m), dict(s.b), s.cmp)
            nxt = a + i.size; outs = []
            if m == 'jmp':
                if i.operands[0].type == X.X86_OP_IMM: ts = [i.operands[0].imm]
                else: ts = self.indirect[a] = self.resolve(s, i)
                outs = [(t, s) for t in ts if self.inside(t) and t != self.entry]
                self.targets[a] = ts
            elif m.startswith('j'):
                if i.operands[0].type != X.X86_OP_IMM: raise Declined('unknown jump')
                t = i.operands[0].imm; cc = CC.get(m); s2 = s.copy()
                self.learn(s2, cc); self.learn(s, {'a': 'be', 'ae': 'b'}.get(cc))
                self.targets[a] = [t]; outs = [(t, s2), (nxt, s)] if self.inside(t) else [(nxt, s)]
            elif m in ('ret', 'hlt', 'ud2'): outs = []
            else:
                if m == 'call' and i.operands[0].type != X.X86_OP_IMM: self.indirect[a] = self.resolve(s, i)
                self.expire(s, a, lambda e: e[0] == 'sym' and a in e[1:3])
                self.step(s, i)
                if m == 'call' or any(o.type == X.X86_OP_MEM and o.access & C.CS_AC_WRITE for o in i.operands) and not self.is_stack(self.ea(s, i, next(o for o in i.operands if o.type == X.X86_OP_MEM).mem)):
                    self.expire(s, a, lambda e: e[0] == 'ld' and not (e[2][0] == '+' and self.img.fixed(e[2][2]) or e[2][0] == 'k' and self.img.fixed(e[2][1])))
                outs = [(nxt, s)]
            self.succ[a] = [t for t, _ in outs]
            for k, (t, st) in enumerate(outs):
                self.edges.setdefault(t, {})[(a, k)] = st.copy() if len(outs) > 1 else st
                if t not in work: work.append(t)
        # last look at every indirect jump, now that all paths are known
        for a in self.indirect:
            if self.resolve(self.join_edges(a), self.at(a)) != self.indirect[a]: raise Declined('targets did not settle')

    # ---- graph of blocks
    def blocks(self):
        reach, st = {self.entry}, [self.entry]
        while st:
            for t in self.succ[st.pop()]:
                if t not in reach: reach.add(t); st.append(t)
        pred = {a: [] for a in reach}
        for a in reach:
            for t in dict.fromkeys(self.succ[a]): pred[t].append(a)
        lead = {self.entry} | {a for a in reach if len(pred[a]) != 1 or len(set(self.succ[pred[a][0]])) != 1
                               or self.insn[pred[a][0]].mnemonic.split()[-1].startswith('j')}
        G = {}
        for l in lead:
            body, a = [], l
            while True:
                i = self.insn[a]; m = i.mnemonic.split()[-1]
                if m == 'jmp':
                    ts = self.targets[a]
                    if a in self.indirect: term = ('table', i, ts)
                    else: term = ('goto', ts[0]) if self.inside(ts[0]) and ts[0] != self.entry else ('tail', ts[0])
                    break
                if m.startswith('j'): term = ('if', i, self.targets[a][0], a + i.size); break
                if m in ('ret', 'hlt', 'ud2'): term = (m,); body.append(i); break
                if m not in ('nop', 'endbr64'): body.append(i)
                a += i.size
                if a in lead: term = ('goto', a); break
            G[l] = [body, term]
        # an empty block that only moves on is not a step: point its arrows at where it goes
        fwd = {l: t[1] for l, (b, t) in G.items() if not b and t[0] == 'goto' and l != self.entry and t[1] != l}
        def f(x):
            seen = set()
            while x in fwd and x not in seen: seen.add(x); x = fwd[x]
            return x
        for l in G:
            t = G[l][1]
            if t[0] == 'goto': G[l][1] = ('goto', f(t[1]))
            elif t[0] == 'if':
                G[l][1] = ('if', t[1], f(t[2]), f(t[3]))
                if G[l][1][2] == G[l][1][3]: G[l][1] = ('goto', G[l][1][2])
            elif t[0] == 'table': G[l][1] = ('table', t[1], [f(x) for x in t[2]])
        return G

    def to_vertex(self):
        """Returns (text lines, stats). `if` conditions are x86 condition codes over the last comparison."""
        G = self.blocks()
        def succs(l):
            t = G[l][1]
            if t[0] == 'goto': return [t[1]]
            if t[0] == 'if': return [t[2], t[3]]
            if t[0] == 'table': return list(dict.fromkeys(x for x in t[2] if x in G))
            return []
        order, seen = [], set()
        stack = [(self.entry, iter(succs(self.entry)))]; seen.add(self.entry)
        while stack:
            l, it = stack[-1]
            for t in it:
                if t not in seen: seen.add(t); stack.append((t, iter(succs(t)))); break
            else: order.append(l); stack.pop()
        order.reverse(); num = {l: k for k, l in enumerate(order)}
        pred = {l: [] for l in order}
        for l in order:
            for t in succs(l): pred[t].append(l)
        idom = {self.entry: self.entry}; ch = True
        while ch:
            ch = False
            for l in order[1:]:
                ps = [p for p in pred[l] if p in idom]; d = ps[0]
                for p in ps[1:]:
                    x, y = p, d
                    while x != y:
                        while num[x] > num[y]: x = idom[x]
                        while num[y] > num[x]: y = idom[y]
                    d = x
                if idom.get(l) != d: idom[l] = d; ch = True
        join = {l for l in order if len(pred[l]) > 1 or (l == self.entry and pred[l])}
        kids = {l: [k for k in order if k != l and idom[k] == l and k in join] for l in order}
        out, place, njoin, nbranch = [], {}, 0, 0

        def go(t, ind):
            if t in join: out.append((ind, 'move', t))
            else: block(t, ind)

        def block(l, ind):
            nonlocal njoin, nbranch
            if l in join: place[l] = njoin; njoin += 1; out.append((ind, 'line', 'node'))
            body, t = G[l]
            for i in body:
                if i.address in self.indirect:
                    nbranch += 1
                    for k, x in enumerate(self.indirect[i.address]):
                        out.append((ind, 'line', f'{"else " if k else ""}if target of [{i.op_str}] is {x:#x}'))
                        out.append((ind + 1, 'line', f'{i.address:#x}: call {x:#x}   # {self.img.func_name(x)}'))
                else:
                    note = f'   # {self.img.func_name(i.operands[0].imm)}' if i.mnemonic == 'call' else ''
                    out.append((ind, 'line', f'{i.address:#x}: {i.mnemonic} {i.op_str}'.rstrip() + note))
            if t[0] == 'goto': go(t[1], ind)
            elif t[0] == 'tail': out.append((ind, 'line', f'end {t[1]:#x}   # {self.img.func_name(t[1])}'))
            elif t[0] == 'if':
                nbranch += 1
                out.append((ind, 'line', f'if {t[1].mnemonic[1:]}')); go(t[2], ind + 1)
                out.append((ind, 'line', 'else')); go(t[3], ind + 1)
            elif t[0] == 'table':
                nbranch += 1
                raw = self.targets[t[1].address]; groups = {}
                for r, x in zip(raw, t[2]): groups.setdefault(x, []).append(r)
                for k, (x, rs) in enumerate(groups.items()):
                    out.append((ind, 'line', f'{"else " if k else ""}if target of [{t[1].op_str}] is {", ".join(f"{r:#x}" for r in rs)}'))
                    if x in G: go(x, ind + 1)
                    else: out.append((ind + 1, 'line', f'end {x:#x}   # {self.img.func_name(x)}'))
            for k in kids[l]: block(k, ind)
        sys.setrecursionlimit(10000)
        block(self.entry, 0)
        lines, seen_j = [], 0
        for ind, kind, v in out:
            if kind == 'move':
                d = place[v] - seen_j + 1          # joins ahead (or, if <= 0, behind)
                v = (f'next {d}' if d > 0 else f'jump {1 - d}')
            elif v == 'node': seen_j += 1
            lines.append('    ' * ind + v)
        return lines, dict(blocks=len(order), joins=njoin, branches=nbranch, indirect=len(self.indirect))


if __name__ == '__main__':
    r = Recover(Image(sys.argv[1]), sys.argv[2]); L, st = r.to_vertex()
    print('\n'.join(L)); print('#', st)
