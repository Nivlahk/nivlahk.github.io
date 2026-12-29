"""Runs the GPU structuring test in the browser (Pyodide), using the same vx.py and structure.py as the published run.

For each seed: generate a random Vertex program, build its control-flow graph, check whether the graph is
reducible, copy code (controlled node splitting) until it is, structure it, and check the structured program
against a reference interpreter on 4 inputs. The naga validation and WebGPU run are not repeated here.
"""
import random, copy
import vx, structure as S


def run(mode, seeds, lo, hi, width, show=-1):
    vx.WIDTH[0] = width
    rows, sample = [], None
    for seed in seeds:
        prog, nj = vx.generate(seed, mode, lo, hi)
        g = vx.build_cfg(prog); counted = vx.counted_nodes(g)
        n = vx.real_size(g)
        ins = [[random.Random(seed * 7 + k).randrange(97) for _ in range(4)] for k in range(4)]
        ref = [vx.run_cfg(g, counted, i) for i in ins]
        g2 = copy.deepcopy(g)
        red = S.is_reducible(g2)
        cp = S.split_until_reducible(g2, 50 * n)
        r = dict(seed=seed, n=n, reducible=red, blowup=cp is None)
        if cp is not None:
            ast, _ = S.delabel(S.general_structure(g2, counted))
            r['after'] = vx.real_size(g2)
            r['equiv'] = [S.run_struct(ast, counted, i) for i in ins] == ref
            if seed == show:
                t = vx.to_text(prog)
                sample = dict(text='\n'.join(t) if isinstance(t, list) else str(t), wgsl=S.wgsl(ast, counted))
        rows.append(r)
    return dict(rows=rows, sample=sample)
