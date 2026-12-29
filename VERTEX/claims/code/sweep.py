import copy, json, statistics as st, time, sys
import vx, structure as S
rows = []
for lo, hi, w in [(10, 26, 3), (40, 60, 5), (90, 130, 8)]:
    vx.WIDTH[0] = w
    for mode in ('scoped', 'any'):
        n0s, irr, gr, blow, copies = [], 0, [], 0, []
        for seed in range(300):
            prog, nj = vx.generate(10_000 + seed, mode, lo, hi)
            g = vx.build_cfg(prog); n0 = vx.real_size(g); n0s.append(n0)
            if not S.is_reducible(g):
                irr += 1
                g2 = copy.deepcopy(g)
                cp = S.split_until_reducible(g2, 50 * n0)
                if cp is None: blow += 1
                else: gr.append(vx.real_size(g2) / n0)
        gr.sort()
        row = dict(budget=f'{lo}-{hi}', mode=mode, median_nodes=st.median(n0s), irreducible=irr,
                   growth_median=round(st.median(gr), 2) if gr else None,
                   growth_p90=round(gr[int(.9*len(gr))], 2) if gr else None,
                   growth_max=round(gr[-1], 2) if gr else None, blowups=blow)
        rows.append(row); print(row, flush=True)
json.dump(rows, open('sweep.json', 'w'), indent=1)
