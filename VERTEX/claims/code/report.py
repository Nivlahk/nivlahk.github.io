import json, statistics as st
R = [json.loads(l) for l in open('results.jsonl')]
def pct(a, b): return f'{a}/{b} ({100*a/b:.1f}%)' if b else '0/0'
for mode in ('scoped', 'any'):
    rs = [r for r in R if r['mode'] == mode]; n = len(rs)
    ok = [r for r in rs if not r['blowup']]
    irr = [r for r in rs if not r['reducible']]
    print(f'== {mode}: {n} programs, real nodes median {st.median(r["n_real"] for r in rs)}')
    print('  irreducible            ', pct(len(irr), n))
    print('  needed copying         ', pct(sum(r['copies'] > 0 for r in ok), n))
    if irr:
        okirr = [r for r in irr if not r['blowup']]
        gr = sorted(r['n_after'] / r['n_real'] for r in okirr)
        print('  blew up (>50x)         ', pct(sum(r['blowup'] for r in irr), len(irr)), 'of irreducible')
        print(f'  growth when irreducible: median {st.median(gr):.2f}x  p90 {gr[int(.9*len(gr))]:.2f}x  max {gr[-1]:.2f}x')
        print('  irreducible <-> has a jump into a loop it is not inside:',
              'irr&enter', sum(1 for r in rs if not r['reducible'] and r['entering_jumps']),
              'irr&no-enter', sum(1 for r in rs if not r['reducible'] and not r['entering_jumps']),
              'red&enter', sum(1 for r in rs if r['reducible'] and r['entering_jumps']))
    print('  general: equiv', pct(sum(r['gen_equiv'] for r in ok), len(ok)), ' naga', pct(sum(r['gen_naga'] for r in ok), len(ok)),
          ' gpu', pct(sum(r.get('gen_gpu', False) for r in ok if 'gen_gpu' in r), sum('gen_gpu' in r for r in ok)))
    print(f'  general: size median {st.median(r["gen_size"] for r in ok)}  multilevel jumps mean {st.mean(r["gen_multilevel"] for r in ok):.2f}')
    if mode == 'scoped':
        print('  direct:  equiv', pct(sum(r['dir_equiv'] for r in rs), n), ' naga', pct(sum(r['dir_naga'] for r in rs), n),
              ' gpu', pct(sum(r.get('dir_gpu', False) for r in rs if 'dir_gpu' in r), sum('dir_gpu' in r for r in rs)))
        print(f'  direct:  size median {st.median(r["dir_size"] for r in rs)}  multilevel jumps mean {st.mean(r["dir_multilevel"] for r in rs):.2f}'
              f'  programs with any flag {pct(sum(r["dir_multilevel"]>0 for r in rs), n)}')
        ratio = sorted(r['gen_size'] / r['dir_size'] for r in rs)
        print(f'  general/direct size: median {st.median(ratio):.2f}  max {ratio[-1]:.2f}')
