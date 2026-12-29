"""Is the checker able to fail? Break one thing in each recovered text (a condition or a jump count) and count how often it notices.
Only lines that some test actually reaches are broken, since a change to unreached code can't show."""
import json, os, random, subprocess
import recover as R, run_vertex as V
random.seed(1)
GRID = [(a, b) for a in range(-3, 45) for b in (0, 3, 6, 1234)]
FLIP = {'e': 'ne', 'ne': 'e', 'a': 'be', 'be': 'a', 'b': 'ae', 'ae': 'b', 'g': 'le', 'le': 'g', 'l': 'ge', 'ge': 'l', 's': 'ns', 'ns': 's'}
class Watch(V.Program):
    def choose(self, m, k): self.hit.add(k); return super().choose(m, k)
tried = caught = 0; missed = []
for row in json.load(open('indirect_results.json')):
    if row['result'] != 'match': continue
    tag = f"{row['program']}_{row['compiler']}{row['opt']}"
    img = R.Image('build/' + tag); rec = R.Recover(img, 'f'); text, _ = rec.to_vertex(); m = V.Machine(img)
    native = [int(x) for x in subprocess.run(['build/' + tag], capture_output=True, text=True).stdout.split()]
    w = Watch(text, rec); w.hit = set()
    for g in GRID: m.reset(); w.run(m, g)
    sites = [k for k in w.hit if text[k].split()[-1] in FLIP and 'target' not in text[k]]
    sites += [k for k in range(1, len(text)) if text[k].strip().startswith(('next ', 'jump ')) and k - 1 in w.hit]
    for k in random.sample(sites, min(2, len(sites))):
        t = list(text); ind = t[k][:len(t[k]) - len(t[k].lstrip())]; ws = t[k].split()
        t[k] = ind + ' '.join(ws[:-1] + ([FLIP[ws[-1]]] if ws[-1] in FLIP else [str(int(ws[-1]) + 1)]))
        bad = False; p = V.Program(t, rec)
        for g, want in zip(GRID, native):
            m.reset()
            try: p.run(m, g, 20000); got = m.result(); got -= (got >> 63) << 64
            except Exception: bad = True; break
            if got != want: bad = True; break
        tried += 1; caught += bad
        if not bad: missed.append([tag, text[k].strip(), t[k].strip()])
print('broken copies caught:', caught, 'of', tried); print(missed)
json.dump(dict(tried=tried, caught=caught, missed=missed), open('sabotage_results.json', 'w'))
