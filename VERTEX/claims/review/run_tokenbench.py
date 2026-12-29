#!/usr/bin/env python3
"""Run the token-cost benchmark: 60 bugs hidden in refactor PRs x 3 arms (diff / diff+ddiff / ddiff+code).

  export GEMINI_API_KEY=...            # or ANTHROPIC_API_KEY for --provider anthropic
  python3 run_tokenbench.py                         # gemini-3.5-flash, 1 sample per task and arm
  python3 run_tokenbench.py --samples 2 --rpm 60    # paid tier: more samples, faster
  python3 run_tokenbench.py --provider ollama --model qwen3:8b

Results go to tokenbench_results.jsonl (one line per call). Re-running resumes where it stopped.
Then: python3 report_tokenbench.py
"""
import argparse, json, os, random, re, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

ap = argparse.ArgumentParser()
ap.add_argument('--provider', default='gemini', choices=['gemini', 'anthropic', 'ollama'])
ap.add_argument('--model', default=None)
ap.add_argument('--samples', type=int, default=1)
ap.add_argument('--rpm', type=float, default=10, help='requests per minute (Gemini free tier is about 10)')
ap.add_argument('--workers', type=int, default=4)
ap.add_argument('--out', default='tokenbench_results.jsonl')
ap.add_argument('--tasks', default='tokenbench_tasks.json')
ap.add_argument('--limit', type=int, default=0, help='only the first N tasks (for a smoke test)')
a = ap.parse_args()
MODEL = a.model or {'gemini': 'gemini-3.5-flash', 'anthropic': 'claude-sonnet-5-5', 'ollama': 'qwen3:8b'}[a.provider]
if a.provider == 'ollama': a.workers = 1

# ---------------------------------------------------------------- progress bars (tqdm if present, else a plain one)
try:
    from tqdm import tqdm
except ImportError:
    class tqdm:
        def __init__(self, total, desc='', position=0, **k): self.n, self.total, self.desc, self.post, self.t0 = 0, total, desc, '', time.time()
        def update(self, k=1):
            self.n += k; el = time.time() - self.t0; eta = el / self.n * (self.total - self.n) if self.n else 0
            w = 30; f = int(w * self.n / max(self.total, 1))
            sys.stdout.write(f'\r{self.desc} [{"#" * f}{"." * (w - f)}] {self.n}/{self.total}  eta {eta / 60:4.1f} min  {self.post}  ')
            sys.stdout.flush()
        def set_postfix_str(self, s): self.post = s
        def close(self): print()


def post(url, body, headers):
    req = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json', **headers})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())


def call(prompt):
    """-> (text, prompt_tokens, thinking_tokens, output_tokens)"""
    if a.provider == 'gemini':
        key = os.environ['GEMINI_API_KEY']
        r = post(f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent',
                 {'contents': [{'role': 'user', 'parts': [{'text': prompt}]}]}, {'x-goog-api-key': key})
        u = r.get('usageMetadata', {})
        parts = r.get('candidates', [{}])[0].get('content', {}).get('parts', [])
        text = ''.join(p.get('text', '') for p in parts if not p.get('thought'))
        return text, u.get('promptTokenCount', 0), u.get('thoughtsTokenCount', 0), u.get('candidatesTokenCount', 0)
    if a.provider == 'anthropic':
        r = post('https://api.anthropic.com/v1/messages',
                 {'model': MODEL, 'max_tokens': 8000, 'messages': [{'role': 'user', 'content': prompt}]},
                 {'x-api-key': os.environ['ANTHROPIC_API_KEY'], 'anthropic-version': '2023-06-01'})
        text = ''.join(b.get('text', '') for b in r['content'] if b['type'] == 'text')
        return text, r['usage']['input_tokens'], 0, r['usage']['output_tokens']
    r = post('http://localhost:11434/api/chat', {'model': MODEL, 'stream': False, 'options': {'num_ctx': 16384}, 'messages': [{'role': 'user', 'content': prompt}]}, {})
    msg = r.get('message', {})
    think = len(msg.get('thinking', '') or '') // 4                      # Ollama counts thinking inside eval_count
    return msg.get('content', ''), r.get('prompt_eval_count', 0), think, max(r.get('eval_count', 0) - think, 0)


def grade(text, truth):
    m = re.search(r'\{.*\}', text, re.S)
    ans = ''
    if m:
        try: ans = str(json.loads(m.group(0)).get('function', ''))
        except Exception: pass
    if not ans:
        m = re.search(r'"function"\s*:\s*"([^"]+)"', text); ans = m.group(1) if m else text[:80]
    last = re.split(r'[.:/\s]', re.sub(r'\(.*', '', ans.strip()).strip('`'))[-1]
    return ans, any(last == t.split('.')[-1] for t in truth)


# ---------------------------------------------------------------- the run
tasks = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), a.tasks)))
if a.limit: tasks = tasks[:a.limit]
done = set()
if os.path.exists(a.out):
    for l in open(a.out):
        r = json.loads(l)
        if r.get('model') == MODEL and 'error' not in r: done.add((r['id'], r['arm'], r['sample']))
jobs = [(t, arm, s) for t in tasks for arm in t['prompts'] for s in range(a.samples) if (t['id'], arm, s) not in done]
random.seed(1); random.shuffle(jobs)                                     # interleave arms so drift hits all equally
print(f'{MODEL} via {a.provider}: {len(tasks)} tasks x 3 arms x {a.samples} samples = {len(tasks) * 3 * a.samples} calls, '
      f'{len(done)} already done, {len(jobs)} to go')

lock, last_call = threading.Lock(), [0.0]
stats = {arm: [0, 0, 0] for arm in ('diff', 'diff+ddiff', 'ddiff+code')}   # calls, correct, total tokens
bars = {'all': tqdm(total=len(jobs), desc='all calls   ', position=0)}
for i, arm in enumerate(stats):
    bars[arm] = tqdm(total=sum(1 for j in jobs if j[1] == arm), desc=f'{arm:12s}', position=i + 1)


def work(job):
    t, arm, s = job
    for attempt in range(8):
        with lock:                                                       # pace to --rpm
            wait = last_call[0] + 60 / a.rpm - time.time()
            last_call[0] = max(time.time(), last_call[0] + 60 / a.rpm)
        if wait > 0: time.sleep(wait)
        t0 = time.time()
        try:
            text, pt, th, ot = call(t['prompts'][arm])
            ans, ok = grade(text, t['truth'])
            return {'id': t['id'], 'class': t['class'], 'arm': arm, 'sample': s, 'model': MODEL, 'ok': ok, 'answer': ans,
                    'truth': t['truth'], 'ddiff_flags_truth': t['ddiff_flags_truth'], 'prompt_tokens': pt,
                    'thinking_tokens': th, 'output_tokens': ot, 'seconds': round(time.time() - t0, 1), 'text': text[:600]}
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors='replace')[:300]
            if e.code in (429, 500, 503): time.sleep(min(10 * 2 ** attempt, 120)); continue
            return {'id': t['id'], 'arm': arm, 'sample': s, 'model': MODEL, 'error': f'{e.code} {body}'}
        except Exception as e:
            time.sleep(5); err = repr(e)
    return {'id': t['id'], 'arm': arm, 'sample': s, 'model': MODEL, 'error': 'gave up after retries'}


with open(a.out, 'a') as f, ThreadPoolExecutor(a.workers) as ex:
    for fut in as_completed([ex.submit(work, j) for j in jobs]):
        r = fut.result()
        f.write(json.dumps(r) + '\n'); f.flush()
        bars['all'].update(1)
        if 'error' in r:
            print('\nERROR', r['id'], r['arm'], r['error'][:200])
            if r['error'][:3] in ('400', '401', '403', '404'): print('Fix the key or model name and re-run.'); os._exit(1)
            continue
        st = stats[r['arm']]; st[0] += 1; st[1] += r['ok']; st[2] += r['prompt_tokens'] + r['thinking_tokens'] + r['output_tokens']
        bars[r['arm']].update(1)
        bars[r['arm']].set_postfix_str(f'correct {st[1]}/{st[0]}  avg tokens {st[2] // st[0]}')
for b in bars.values(): b.close()
print('\nDone. Now run: python3 report_tokenbench.py')
