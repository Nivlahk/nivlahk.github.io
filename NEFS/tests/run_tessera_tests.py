#!/usr/bin/env python3
"""
Regression tests for the Tessera renderer (NEFS/index.html).

Runs the page headlessly and checks:
  1. 50 language sets       -- every symbol renders as a glyph (no plain-text fallback)
  2. 20 full sentences      -- the UDHR Article 1 sentence in the 20 most-spoken languages
  3. sound chart            -- "Every sound has its own glyph"
  4. PHOIBLE                -- 3,020 phoneme inventories: share with no fallbacks,
                               share where two phonemes of one language draw identically
  5. scorecard              -- plain Tessera's five scores haven't dropped
  6. real scripts           -- all of them load and open
  7. page errors            -- no JavaScript errors

Exit code 0 if everything is at least as good as BASELINE, 1 otherwise.

Setup (WSL, once):
    pip install playwright tqdm
    python -m playwright install --with-deps chromium
Run (from the repo root):
    python NEFS/tests/run_tessera_tests.py
"""
import asyncio, collections, csv, io, json, os, sys, urllib.request, zipfile
from pathlib import Path
from tqdm import tqdm
from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
PAGE = (HERE.parent / "index.html").resolve()
CACHE = HERE / ".cache"
PHOIBLE_ZIP = "https://github.com/phoible/dev/raw/master/data/phoible.csv.zip"

# Results as of 2026-12-21. Tighten these when things improve.
BASELINE = {"sets_with_fallbacks": 0, "sentences_with_fallbacks": 0,
            "phoible_clean_pct": 99.6, "phoible_collision_pct": 5.1,
            "scores": {"atomic": 99, "write": 40, "read": 59, "faith": 100, "learn": 80}}   # read can differ by a point between browsers

SETS = json.loads((HERE / "tessera_test_data.json").read_text(encoding="utf8"))

TOKENS_JS = r"""(t) => tokenize(t).map(g => g.unknown ? {u: g.unknown} : {})"""
RENDER_JS = r"""(list) => {
  const vis = g => { const solid = new Set(g.strokes.filter(s => !s.dash).map(strokeKey));
    return g.strokes.filter(s => !(s.dash && solid.has(strokeKey(Object.assign({}, s, {dash: 0}))))).map(strokeKey).sort().join('|'); };
  return list.map(p => { const segs = tokenize(p); const unk = [];
    const sig = segs.map(g => { if (g.unknown){ unk.push(g.unknown); return 'U:' + g.unknown; }
      if (g.wb) return '_'; if (g.len) return 'LEN' + g.len;
      return (g.sep ? 'S:' : '') + (g.texture === 'dashed' ? 'T:' : '') + vis(g); }).join(' / ');
    return [p, sig, unk]; }); }"""


def phoible_rows():
    CACHE.mkdir(exist_ok=True)
    z = CACHE / "phoible.csv.zip"
    if not z.exists():
        print("Downloading PHOIBLE (one time)...")
        with urllib.request.urlopen(PHOIBLE_ZIP) as r, open(z, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            with tqdm(total=total, unit="B", unit_scale=True, desc="PHOIBLE download") as bar:
                while chunk := r.read(1 << 16):
                    f.write(chunk); bar.update(len(chunk))
    with zipfile.ZipFile(z) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".csv"))
        return list(csv.DictReader(io.TextIOWrapper(zf.open(name), encoding="utf8")))


async def main():
    results, failures = {}, []
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
        page = await browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(PAGE.as_uri())
        await page.wait_for_function("typeof tokenize === 'function'")

        # 1 + 2: language sets and sentences
        for key, label in (("sets", "50 language sets"), ("sentences", "20 sentences")):
            bad = []
            for name, text in tqdm(SETS[key].items(), desc=label, unit="lang"):
                unk = [t["u"] for t in await page.evaluate(TOKENS_JS, text) if "u" in t]
                if unk: bad.append(f"{name}: {' '.join(sorted(set(unk)))}")
            results[f"{key}_with_fallbacks"] = len(bad)
            for b in bad: print(f"  fallback in {b}")

        # 3: sound chart
        clash = await page.evaluate("document.getElementById('clash').innerText")
        results["chart_ok"] = "Every sound has its own glyph" in clash
        if not results["chart_ok"]: failures.append("sound chart: " + clash.strip()[:200])

        # 5: scorecard, on a fresh copy of Tessera
        results["scores"] = await page.evaluate("""() => { SCRIPT = freshScript(); SC.set = 'all'; const r = scAll();
            return Object.fromEntries(['atomic', 'write', 'read', 'faith', 'learn'].map(k => [k, Math.round(r[k].score * 10) / 10])); }""")
        for k, v in BASELINE["scores"].items():
            if results["scores"][k] < v: failures.append(f"scorecard: {k} is {results['scores'][k]}, was {v}")

        # 6: real scripts load, and every breakdown opens
        opened = await page.evaluate("""async () => { renderScores(); if (!SC.more) document.getElementById('scMoreBtn').click();
            for (const x of SC_REAL) document.querySelector(`[data-open="${x.id}"]`).click();
            const t = document.getElementById('scReal').innerText;
            return [SC_REAL.length, document.querySelectorAll('#scReal .why').length, /undefined|NaN|null/.test(t)]; }""")
        results["real_scripts"] = opened[0]
        if opened[0] < 28 or opened[0] != opened[1] or opened[2]: failures.append(f"real scripts: {opened}")

        # 4: PHOIBLE
        rows = phoible_rows()
        inv = collections.defaultdict(set)
        for x in rows: inv[x["InventoryID"]].add(x["Phoneme"])
        phonemes = sorted({ph for s in inv.values() for ph in s})
        rendered = {}
        step = 200
        for i in tqdm(range(0, len(phonemes), step), desc="PHOIBLE phonemes", unit="batch"):
            for ph, sig, unk in await page.evaluate(RENDER_JS, phonemes[i:i + step]):
                rendered[ph] = (sig, unk)
        clean = coll = 0
        pairs = collections.Counter()
        for s in tqdm(inv.values(), desc="PHOIBLE inventories", unit="inv"):
            if not any(rendered[ph][1] for ph in s): clean += 1
            by = collections.defaultdict(list)
            for ph in s: by[rendered[ph][0]].append(ph)
            hit = [sorted(l) for l in by.values() if len(l) > 1]
            if hit: coll += 1
            for l in hit: pairs[" = ".join(l)] += 1
        n = len(inv)
        results["phoible_clean_pct"] = round(100 * clean / n, 1)
        results["phoible_collision_pct"] = round(100 * coll / n, 1)
        results["page_errors"] = errors
        await browser.close()

    print("\nRESULTS")
    print(f"  language sets with fallbacks : {results['sets_with_fallbacks']}")
    print(f"  sentences with fallbacks     : {results['sentences_with_fallbacks']}")
    print(f"  sound chart                  : {'every sound has its own glyph' if results['chart_ok'] else 'CLASH'}")
    print("  scorecard                    : " + ", ".join(f"{k} {v}" for k, v in results["scores"].items()))
    print(f"  PHOIBLE, no fallbacks        : {results['phoible_clean_pct']}% of inventories")
    print(f"  PHOIBLE, collisions          : {results['phoible_collision_pct']}% of inventories")
    print(f"  page errors                  : {len(results['page_errors'])}")
    print("  most common collisions       :", ", ".join(f"{k} ({c})" for k, c in pairs.most_common(8)))

    if results["sets_with_fallbacks"] > BASELINE["sets_with_fallbacks"]: failures.append("language sets regressed")
    if results["sentences_with_fallbacks"] > BASELINE["sentences_with_fallbacks"]: failures.append("sentences regressed")
    if results["phoible_clean_pct"] < BASELINE["phoible_clean_pct"]: failures.append("PHOIBLE coverage regressed")
    if results["phoible_collision_pct"] > BASELINE["phoible_collision_pct"]: failures.append("PHOIBLE collisions regressed")
    failures += [f"page error: {e}" for e in results["page_errors"]]
    print("\n" + ("PASS" if not failures else "FAIL\n  " + "\n  ".join(failures)))
    (HERE / "last_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf8")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
