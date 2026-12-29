import copy, json, statistics as st, time
import vx, structure as S, signal
class TO(Exception): pass
def _h(*a): raise TO
signal.signal(signal.SIGALRM, _h)
timeouts = 0
vx.WIDTH[0] = 12
n0s, irr, gr, blow, t0 = [], 0, [], 0, time.time()
for seed in range(40):
    prog, nj = vx.generate(10_000 + seed, 'any', 180, 240)
    g = vx.build_cfg(prog); n0 = vx.real_size(g); n0s.append(n0)
    if not S.is_reducible(g):
        irr += 1
        g2 = copy.deepcopy(g)
        signal.alarm(60)
        try:
            cp = S.split_until_reducible(g2, 50 * n0)
            signal.alarm(0)
            if cp is None: blow += 1
            else: gr.append(vx.real_size(g2) / n0)
        except TO:
            timeouts += 1
    if seed % 5 == 0: print(seed, round(time.time()-t0), flush=True)
gr.sort()
row = dict(budget='180-240', mode='any', programs=40, median_nodes=st.median(n0s), irreducible=irr,
           growth_median=round(st.median(gr), 2), growth_p90=round(gr[int(.9*len(gr))], 2), growth_max=round(gr[-1], 2), blowups=blow, timeouts_60s=timeouts)
print(row); json.dump(row, open('sweep_big.json', 'w'))
