# PhonoTally library

Saves children (by code), speech samples and reports to a “PhonoTally” folder in each clinician's **own Google Drive**, and compares sessions over time. Built on [`nivlahkicebolt`](../../../icebolt) 1.2 or later. This site never receives any of it.

| File | Role |
|---|---|
| `schema.dbml` | `children` and `sessions` |
| `icebolt.schema.lock.json` | Schema history (commit it). Lets every future schema change upgrade saved files |
| `src/main.ts` | The “Saved children” section |
| `src/progress.ts` | Comparing sessions: no DOM, no database |
| `test/browser.test.py` | The page in a real browser, against a fake Google and a fake Drive |
| `../../PHONOTALLY/library.js` | Built bundle the page loads (commit it) |

## Rebuild (WSL)

```bash
cd ~/nivlahk.github.io/tools/phonotally-library
npm install
npm run build
```

`npm install` expects Icebolt at `~/icebolt`, built with `npm run build`.

## Rules to keep

- **Names are never saved.** `namelessReport()` in the page empties the name before a report is stored.
- **Scores are recomputed** from the raw transcription every time. If a change to the engine can change a score, bump `SCORER` in `PHONOTALLY/index.html`: older reports then reopen exactly as written.
- **Words on screen belong to one child.** Clear and the example cases detach them; saving to a different child is not offered.
- **A saved report is untrusted input.** It only comes back through `cleanReport()`.
- **No analytics or error reporting** on the page. The site must never receive client data.

The section stays hidden until `data-google-client-id` in `PHONOTALLY/index.html` is filled in.
