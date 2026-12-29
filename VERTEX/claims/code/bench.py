"""Benchmark: scoped jumps vs any-join jumps, structured for WGSL.

For every generated program:
  * build its control-flow graph; is it reducible?
  * general structurer (graph analysis + node splitting): copies made, code growth, flags, size
  * direct lowering from the Vertex text (scoped programs only): flags, size
  * check every structured result against the reference interpreter on 4 random inputs
  * validate every emitted WGSL file with naga
  * run a subset on a real WebGPU stack (wgpu -> naga -> SPIR-V -> Vulkan/llvmpipe)
Writes results.jsonl and prints progress.
"""
import copy, json, random, subprocess, sys, os, time
import vx, structure as S

N = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
NGPU = int(sys.argv[2]) if len(sys.argv) > 2 else 250
CAP = 50                      # give up when splitting grows the program past 50x
os.makedirs('wgsl', exist_ok=True)


def entering_jumps(prog):
    """Count jumps that land on a join inside a loop the jump is not inside."""
    inside = {}     # join id -> set of while ids it sits inside
    jumps = []      # (target, set of enclosing whiles)

    def walk(stmts, enc):
        for s in stmts:
            k = s['k']
            if k == 'while':
                inside[s['jh']] = set(enc)            # entering at the head is a normal loop entry
                walk(s['body'], enc | {id(s)})
                inside[s['jx']] = set(enc)
            elif k == 'if':
                walk(s['then'], enc); walk(s['else'], enc)
            elif k == 'node':
                inside[s['jid']] = set(enc)
            elif k == 'goto':
                jumps.append((s['t'], set(enc)))
    walk(prog, frozenset())
    return sum(1 for t, enc in jumps if not inside[t] <= enc)


def naga_ok(path):
    try:
        r = subprocess.run(['naga', path], capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return r.returncode == 0 and 'Validation successful' in r.stdout


def main():
    gpu = None
    try:
        import gpu as gpu_mod
        gpu_mod.device(); gpu = gpu_mod
    except Exception as e:
        print('no GPU stack:', e)
    out = open('results.jsonl', 'w')
    t0 = time.time()
    for mode in ('scoped', 'any'):
        for seed in range(N):
            prog, nj = vx.generate(seed, mode)
            g = vx.build_cfg(prog); counted = vx.counted_nodes(g)
            r = random.Random(seed * 1009 + (mode == 'any'))
            ins = [[r.randrange(97) for _ in range(4)] for _ in range(4)]
            ref = [vx.run_cfg(g, counted, i) for i in ins]
            rec = {'mode': mode, 'seed': seed, 'n_real': vx.real_size(g), 'joins': nj,
                   'reducible': S.is_reducible(g), 'entering_jumps': entering_jumps(prog)}
            # general structurer
            g2 = copy.deepcopy(g)
            cp = S.split_until_reducible(g2, CAP * rec['n_real'])
            rec['blowup'] = cp is None
            if cp is not None:
                rec['copies'] = cp
                rec['n_after'] = vx.real_size(g2)
                ast, st = S.delabel(S.general_structure(g2, counted))
                rec['gen_size'] = S.size(ast); rec['gen_multilevel'] = st['multilevel']; rec['gen_checks'] = st['checks']
                rec['gen_equiv'] = [S.run_struct(ast, counted, i) for i in ins] == ref
                src = S.wgsl(ast, counted); p = f'wgsl/{mode}_{seed}_general.wgsl'
                open(p, 'w').write(src); rec['gen_naga'] = naga_ok(p)
                if gpu and seed < NGPU:
                    rec['gen_gpu'] = gpu.run(src, ins[:2]) == ref[:2]
            # direct lowering from the Vertex text
            if mode == 'scoped':
                ast, st = S.delabel(S.direct_lower(prog, g, counted))
                rec['dir_size'] = S.size(ast); rec['dir_multilevel'] = st['multilevel']; rec['dir_checks'] = st['checks']
                rec['dir_equiv'] = [S.run_struct(ast, counted, i) for i in ins] == ref
                src = S.wgsl(ast, counted); p = f'wgsl/{mode}_{seed}_direct.wgsl'
                open(p, 'w').write(src); rec['dir_naga'] = naga_ok(p)
                if gpu and seed < NGPU:
                    rec['dir_gpu'] = gpu.run(src, ins[:2]) == ref[:2]
            out.write(json.dumps(rec) + '\n')
            if seed % 200 == 0:
                print(f'{mode} {seed}/{N}  {time.time() - t0:.0f}s', flush=True)
    out.close()
    print('done', flush=True)


if __name__ == '__main__':
    main()
