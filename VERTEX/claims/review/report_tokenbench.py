#!/usr/bin/env python3
"""Summarise tokenbench_results.jsonl: accuracy and tokens per arm, overall and split."""
import json, math, sys
from collections import defaultdict

path = sys.argv[1] if len(sys.argv) > 1 else 'tokenbench_results.jsonl'
R = [json.loads(l) for l in open(path)]
R = [r for r in R if 'error' not in r]
ARMS = ['diff', 'diff+ddiff', 'ddiff+code']


def wilson(k, n):
    if not n: return (0, 0)
    z, p = 1.96, k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (100 * (c - h), 100 * (c + h))


def table(rows, title):
    print(f'\n{title}  (n = {len(rows) // max(len(ARMS), 1)} per arm)')
    print(f'{"arm":12s} {"correct":>16s} {"prompt":>7s} {"think":>7s} {"output":>7s} {"total":>7s} {"total per correct":>18s}')
    base = None
    for arm in ARMS:
        x = [r for r in rows if r['arm'] == arm]
        if not x: continue
        k = sum(r['ok'] for r in x); n = len(x)
        P = sum(r['prompt_tokens'] for r in x) / n; T = sum(r['thinking_tokens'] for r in x) / n
        O = sum(r['output_tokens'] for r in x) / n; tot = P + T + O
        per = (P + T + O) * n / k if k else float('inf')
        lo, hi = wilson(k, n)
        if base is None: base = per
        print(f'{arm:12s} {k:3d}/{n:<3d} {100 * k / n:3.0f}% [{lo:2.0f}-{hi:3.0f}] {P:7.0f} {T:7.0f} {O:7.0f} {tot:7.0f} {per:10.0f}  ({base / per:.1f}x)' if k else f'{arm:12s} 0/{n}')


models = sorted({r['model'] for r in R})
for m in models:
    X = [r for r in R if r['model'] == m]
    print('=' * 90, f'\nmodel {m}')
    table(X, 'ALL BUGS')
    table([r for r in X if r['class'] == 'values'], 'values-only bugs')
    table([r for r in X if r['class'] == 'control'], 'control-flow bugs')
    table([r for r in X if not r['ddiff_flags_truth']], 'bugs ddiff MISSES (its report calls the buggy function harmless)')
    # paired: same task and sample, diff vs ddiff+code
    by = defaultdict(dict)
    for r in X: by[(r['id'], r['sample'])][r['arm']] = r
    for other in ('diff+ddiff', 'ddiff+code'):
        win = sum(1 for v in by.values() if 'diff' in v and other in v and v[other]['ok'] and not v['diff']['ok'])
        loss = sum(1 for v in by.values() if 'diff' in v and other in v and v['diff']['ok'] and not v[other]['ok'])
        think = [(v['diff']['thinking_tokens'], v[other]['thinking_tokens']) for v in by.values() if 'diff' in v and other in v]
        fewer = sum(1 for d, o in think if o < d)
        print(f'\npaired diff vs {other}: {other} right where diff wrong {win}, the reverse {loss}; '
              f'{other} thought less in {fewer}/{len(think)} pairs')
print('\n"total per correct" = all tokens spent in that arm / number of correct answers; (Nx) = how many times '
      'cheaper than the plain diff arm.')
