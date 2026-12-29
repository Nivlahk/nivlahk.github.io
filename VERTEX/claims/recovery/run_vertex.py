"""Runs the recovered Vertex text. Control flow comes only from the text (joins, ifs, next, jump); each process line is one
machine instruction, executed by the Unicorn CPU emulator so its effect on registers and memory is exact."""
import re, struct
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE, UcError
from unicorn import x86_const as U

STACK, STOP, HEAP = 0x7000_0000_0000, 0x7100_0000_0000, 0x7200_0000_0000
ARGS = [U.UC_X86_REG_RDI, U.UC_X86_REG_RSI, U.UC_X86_REG_RDX, U.UC_X86_REG_RCX]
REG = {n: getattr(U, 'UC_X86_REG_' + n.upper()) for n in 'rax rbx rcx rdx rsi rdi rbp rsp r8 r9 r10 r11 r12 r13 r14 r15 rip'.split()}
def CCF(cc, f):
    c, p, z, s, o = f & 1, f >> 2 & 1, f >> 6 & 1, f >> 7 & 1, f >> 11 & 1
    return bool({'a': not c and not z, 'ae': not c, 'b': c, 'be': c or z, 'e': z, 'ne': not z, 'g': not z and s == o, 'ge': s == o,
                 'l': s != o, 'le': z or s != o, 's': s, 'ns': not s, 'o': o, 'no': not o, 'p': p, 'np': not p}[cc])


class Machine:
    def __init__(self, img):
        self.img, self.uc = img, Uc(UC_ARCH_X86, UC_MODE_64)
        pages = set()
        for v, m, d, _ in img.segs:
            for pg in range(v >> 12, (v + m + 0xfff) >> 12): pages.add(pg)
        for pg in sorted(pages): self.uc.mem_map(pg << 12, 0x1000)
        self.uc.mem_map(STACK, 0x20000); self.uc.mem_map(STOP, 0x1000); self.uc.mem_map(HEAP, 0x10000)
        self.reset()

    def reset(self):
        for v, m, d, _ in self.img.segs: self.uc.mem_write(v, d + b'\0' * (m - len(d)))
        self.uc.mem_write(HEAP, b'\0' * 0x10000)

    def start(self, args):
        for r in REG.values(): self.uc.reg_write(r, 0)
        sp = STACK + 0x1f008 - 8 - 0x100 & ~0xf; sp -= 8
        self.uc.mem_write(sp, struct.pack('<Q', STOP)); self.uc.reg_write(REG['rsp'], sp)
        for r, a in zip(ARGS, args): self.uc.reg_write(r, a & (1 << 64) - 1)

    def result(self):
        return self.uc.reg_read(REG['rax'])

    def raw(self, addr, args, watch=()):
        """Run the original bytes, recording where every watched indirect jump really goes: the run-time ground truth."""
        self.start(args); seen, last = set(), [None]
        def hook(uc, a, n, _):
            if last[0] is not None: seen.add((last[0], a)); last[0] = None
            if a in watch: last[0] = a
        h = self.uc.hook_add(UC_HOOK_CODE, hook) if watch else None
        self.uc.emu_start(addr, STOP, count=2_000_000)
        if h: self.uc.hook_del(h)
        return seen

    def one(self, a, n):                          # one instruction
        self.uc.emu_start(a, a + n, count=1)

    def call(self, a, n, target):
        sp = self.uc.reg_read(REG['rsp']) - 8; ret = a + n
        self.uc.mem_write(sp, struct.pack('<Q', ret)); self.uc.reg_write(REG['rsp'], sp)
        self.uc.emu_start(target, ret, count=2_000_000)


class Program:
    def __init__(self, lines, rec):
        self.L = [(len(l) - len(l.lstrip()), l.split('#')[0].strip()) for l in lines]
        self.rec, self.joins = rec, [k for k, (_, t) in enumerate(self.L) if t == 'node']
        self.size = {a: i.size for a, i in rec.insn.items()}
        self.end = {}
        for k, (ind, t) in enumerate(self.L):     # end of each if/else body
            if t.startswith(('if ', 'else')):
                j = k + 1
                while j < len(self.L) and self.L[j][0] > ind: j += 1
                self.end[k] = j
        self.ind = {i.op_str: i for a, i in rec.insn.items() if a in rec.indirect}

    def target(self, m, i):
        op = i.operands[0]
        if op.type == 1: return m.uc.reg_read(REG[i.reg_name(op.reg)])
        e = op.mem.disp
        if op.mem.base: b = i.reg_name(op.mem.base); e += i.address + i.size if b == 'rip' else m.uc.reg_read(REG[b])
        if op.mem.index: e += m.uc.reg_read(REG[i.reg_name(op.mem.index)]) * op.mem.scale
        return struct.unpack('<Q', m.uc.mem_read(e & (1 << 64) - 1, 8))[0]

    def run(self, m, args, limit=400000):
        import bisect
        m.start(args); k, L, taken = 0, self.L, {}
        for _ in range(limit):
            if k >= len(L): raise RuntimeError('fell off the end of the text')
            ind, t = L[k]
            if t == 'node': k += 1; continue
            if t.startswith('else') and k in taken: pass
            if t.startswith(('next ', 'jump ')):
                n = int(t[5:])
                k = self.joins[bisect.bisect_right(self.joins, k) - 1 + n] if t[0] == 'n' else self.joins[bisect.bisect_right(self.joins, k) - n]
                continue
            if t.startswith('if '):
                k = self.choose(m, k); continue
            if t.startswith('else'):               # reached by finishing an earlier arm: skip the rest of the chain
                k = self.end[k]; continue
            if t.startswith('end '):               # tail call: another function finishes for us
                m.uc.emu_start(int(t.split()[1], 16), STOP, count=2_000_000); return
            a, ins = t.split(': ', 1); a = int(a, 16); mn = ins.split()[0]
            if 'ret' in ins.split()[:2]: return
            if mn == 'call': m.call(a, self.size[a], int(ins.split()[1], 16))
            else: m.one(a, self.size[a])
            k += 1
        raise RuntimeError('step limit')

    def choose(self, m, k):
        ind = self.L[k][0]
        while True:
            t = self.L[k][1]
            if t == 'else': return k + 1
            c = t[t.index('if ') + 3:]
            if c.startswith('target of ['):
                op, ts = re.match(r'target of \[(.*)\] is (.*)$', c).groups()
                ok = self.target(m, self.ind[op]) in [int(x, 16) for x in ts.split(', ')]
            else: ok = CCF(c, m.uc.reg_read(U.UC_X86_REG_EFLAGS))
            if ok: return k + 1
            k = self.end[k]
            if k >= len(self.L) or self.L[k][0] != ind or not self.L[k][1].startswith('else'): raise RuntimeError('no branch matched')
