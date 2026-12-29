import random, copy, vx, structure as S
bad = 0; irr = 0
for mode in ('scoped', 'any'):
    for seed in range(300):
        prog, nj = vx.generate(seed, mode)
        g = vx.build_cfg(prog); counted = vx.counted_nodes(g)
        ins = [[random.Random(seed*7+k).randrange(97) for _ in range(4)] for k in range(4)]
        ref = [vx.run_cfg(g, counted, i) for i in ins]
        g2 = copy.deepcopy(g)
        red = S.is_reducible(g2)
        if not red: irr += 1
        cp = S.split_until_reducible(g2, 50 * vx.real_size(g))
        if cp is None: continue
        ast, st = S.delabel(S.general_structure(g2, counted))
        out = [S.run_struct(ast, counted, i) for i in ins]
        if out != ref: bad += 1; print('GENERAL MISMATCH', mode, seed)
        if mode == 'scoped':
            ast2, st2 = S.delabel(S.direct_lower(prog, g, counted))
            out2 = [S.run_struct(ast2, counted, i) for i in ins]
            if out2 != ref: bad += 1; print('DIRECT MISMATCH', seed, ref, out2)
print('mismatches', bad, 'irreducible', irr)
