"""Compile every program several ways, recover f(), run the recovered Vertex text and compare with the real binary."""
import json, os, subprocess, sys, collections
import recover as R, run_vertex as V
CONFIG = [('gcc', '-O0'), ('gcc', '-O1'), ('gcc', '-O2'), ('gcc', '-Os'), ('clang', '-O0'), ('clang', '-O2')]
GRID = [(a, b) for a in range(-3, 45) for b in (0, 3, 6, 1234)]
os.makedirs('build', exist_ok=True); os.makedirs('recovered', exist_ok=True)
rows = []
for src in sorted(os.listdir('programs')):
    for comp, opt in CONFIG:
        base, ext = src.rsplit('.', 1); tag = f'{base}_{comp}{opt}'; exe = f'build/{tag}'
        subprocess.run([comp, opt, '-w', '-static', '-no-pie', '-fno-pic', '-fno-stack-protector', '-fcf-protection=none', *(['-fno-rtti', '-fno-exceptions'] if ext == 'cc' else []),
                        'programs/' + src, '-o', exe], check=True)
        native = [int(x) for x in subprocess.run([exe], capture_output=True, text=True, check=True).stdout.split()]
        img = R.Image(exe); row = dict(program=base, compiler=comp, opt=opt, tests=len(GRID)); rows.append(row)
        m, truth = V.Machine(img), V.Machine(img)
        try:
            rec = R.Recover(img, 'f'); text, st = rec.to_vertex()
        except R.Declined as e:
            row.update(result='declined', why=str(e)); print(tag, 'DECLINED', e); continue
        open(f'recovered/{tag}.vertex', 'w').write('\n'.join(text) + '\n')
        row.update(st); prog = V.Program(text, rec); ok = 0; seen = set()
        for (a, b), want in zip(GRID, native):
            truth.reset(); seen |= truth.raw(rec.entry, (a, b), set(rec.indirect))
            m.reset()
            try: prog.run(m, (a, b)); got = m.result(); got -= (got >> 63) << 64
            except Exception as e: got = repr(e)
            ok += got == want
            if got != want and 'first_miss' not in row: row['first_miss'] = [a, b, want, got]
        want_t = collections.defaultdict(set)
        for s, t in seen: want_t[s].add(t)
        row['passed'] = ok
        row['missed_targets'] = sum(len(want_t[s] - set(ts)) for s, ts in rec.indirect.items())
        row['listed_targets'] = sum(len(set(ts)) for ts in rec.indirect.values())
        row['seen_targets'] = sum(len(v) for v in want_t.values())
        row['result'] = 'match' if ok == len(GRID) and not row['missed_targets'] else 'WRONG'
        print(tag, row['result'], ok, '/', len(GRID), 'indirect', st['indirect'], 'targets listed/seen/missed', row['listed_targets'], row['seen_targets'], row['missed_targets'], row.get('first_miss', ''), flush=True)
json.dump(rows, open('indirect_results.json', 'w'), indent=0)
print(collections.Counter(r['result'] for r in rows))
