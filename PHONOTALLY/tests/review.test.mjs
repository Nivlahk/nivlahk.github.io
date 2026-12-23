// Tests for clinician review (rejecting process labels), the APTct-compatible distance and the CSV export.
// Run from the PHONOTALLY folder:   node tests/review.test.mjs
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";
// the page imports the NEFS library (../NEFS/js/nefs.mjs); the engine runs with the same copy
import * as nefs from "../../NEFS/js/nefs.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, "..", "index.html"), "utf8");
const slice = (from, to) => {
  const a = html.indexOf(from), b = html.indexOf(to, a);
  if (a < 0 || b < 0) throw new Error(`could not find ${from}`);
  return html.slice(a, b);
};
// the engine, plus the page's pure helpers that the CSV export uses
const src = slice("const NEFS_TABLE", "\nconst ta = document.getElementById")
  + "\nconst PNAME = Object.fromEntries(PROCESSES.map(([k, n]) => [k, n]));\n"
  + slice("function wordChanges(w)", "\nfunction caseInfo()")
  + slice("const csvCell", '\n$("b-csv")')
  + "\n;({ analyzeWord, analyzeSample, labelId, aptctDistance, aptTokens, wordCSV, csvCell, vowelFeats, place, NEFS_TABLE });";
const E = vm.runInNewContext(src, { nefs });

let pass = 0, fail = 0;
const check = (name, cond, detail = "") => { if (cond) pass++; else { fail++; console.log(`FAIL  ${name}${detail ? "  — " + detail : ""}`); } };

// ---- APTct-compatible distance: the worked examples in Bailey et al. (2022), Figures 1–11 -----
for (const [fig, a, b, want] of [
  ["1 (different lengths)", "ɑktəpʊs", "təbɛn", 5.0],
  ["2 (strict order)", "dbkyɯo", "oɯykbd", 8.0],
  ["3 (vowels never stand in for consonants)", "dzθɡħ", "æøɤeə", 10.0],
  ["4 (vowels align first)", "ʋaɳɖi", "wantsdi", 5.0],
  ["5 (one diacritic)", "ʁəkɔnɛt", "ʁəkɔnɛ̠t", 0.5],
  ["6 (three stress marks)", "ˌmaːˈloi̯taˈɦa", "ˈmaːˌloi̯taˌɦa", 1.5],
  ["7 (syllabic consonant)", "pliz", "pl̩iz", 2.0],
  ["8 (tied affricate is one sound)", "d͡ɽò", "t͡ɽò", 1.0],
  ["9 (tied diphthong is one sound)", "hæ͡ɔ", "ha͡ɔ", 1.0],
  ["11 (* as a consonant)", "i‖o‖o", "i‖o*o", 1.0],
]) check(`APTct Figure ${fig}: ${a} vs ${b} = ${want}`, E.aptctDistance(a, b) === want, String(E.aptctDistance(a, b)));
check("APTct: identical words score 0", E.aptctDistance("ˈbʌtɚflaɪ", "ˈbʌtɚflaɪ") === 0);
check("APTct: untied tʃ is two sounds", E.aptTokens("tʃ").length === 2 && E.aptTokens("t͡ʃ").length === 1);
check("APTct: added aspiration costs 0.5", E.aptctDistance("tɑp", "tʰɑp") === 0.5);
check("APTct: ç stays one consonant", E.aptTokens("ç").length === 1);
check("APTct: * may also stand for a vowel", E.aptctDistance("kæt", "k*t") === 1);
check("APTct: /top/, /dop/, /gop/ all score 1 (no feature weighting)",
  ["dɑp", "ɡɑp"].every(p => E.aptctDistance("tɑp", p) === 1));

// ---- the feature distance does weight by features, as the APTct paper's future work asks ----
const fd = (t, p) => E.analyzeWord("", t, p).distance;
check("feature distance: t→d (voicing) < t→ɡ (voicing and place) < t dropped",
  fd("tɑp", "dɑp") < fd("tɑp", "ɡɑp") && fd("tɑp", "ɡɑp") < fd("tɑp", "ɑp"), `${fd("tɑp", "dɑp")} ${fd("tɑp", "ɡɑp")} ${fd("tɑp", "ɑp")}`);

// ---- rejecting labels -----------------------------------------------------------------------
const L = (g, t, p) => ({ gloss: g, target: t, produced: p });
const sample = [L("cat", "kæt", "tæt"), L("cup", "kʌp", "tʌp"), L("dog", "dɔɡ", "dɔ"), L("banana", "bəˈnænə", "ˈnænə"), L("moon", "mun", "mun")];
const base = E.analyzeSample(sample);
const proc = (S, k) => S.procs.find(p => p.key === k);
const cat = base.words[0], ri = cat.rows.findIndex(r => r.procs.includes("velar_fronting"));
check("cat → tat is velar fronting", ri >= 0);
const idCat = E.labelId(cat, ri, "velar_fronting");
const S1 = E.analyzeSample(sample, new Set([idCat]));
check("rejecting one velar-fronting label lowers the count from 2 to 1", proc(base, "velar_fronting").n === 2 && proc(S1, "velar_fronting").n === 1,
  `${proc(base, "velar_fronting").n} → ${proc(S1, "velar_fronting").n}`);
check("opportunities are unchanged", proc(S1, "velar_fronting").of === proc(base, "velar_fronting").of);
check("PCC is unchanged: k→t is still an error", S1.pcc === base.pcc && S1.correct === base.correct);
check("the substitution becomes an other substitution", S1.words[0].rows[ri].procs.join() === "other_sub" && proc(S1, "other_sub").n === 1);
check("the rejected label is recorded on the word", S1.words[0].rejected.length === 1 && S1.words[0].rejected[0].k === "velar_fronting");
check("the sample counts one rejected label", S1.rejected === 1 && base.rejected === 0);
check("the other word is untouched", S1.words[1].found.includes("velar_fronting"));
check("an empty set gives the original analysis", JSON.stringify(E.analyzeSample(sample, new Set())) === JSON.stringify(base));

const dog = base.words[2], rd = dog.rows.findIndex(r => r.procs.includes("fcd"));
const S2 = E.analyzeSample(sample, new Set([E.labelId(dog, rd, "fcd")]));
check("rejecting final consonant deletion removes it", rd >= 0 && !proc(S2, "fcd"));
check("an omitted sound left unlabelled is not an other substitution", S2.words[2].rows[rd].procs.length === 0 && !proc(S2, "other_sub"));

const ban = base.words[3];
check("banana → nana is weak syllable deletion", ban.found.includes("weak_syllable_deletion"));
const S3 = E.analyzeSample(sample, new Set([E.labelId(ban, null, "weak_syllable_deletion")]));
check("rejecting a word-level label removes it", !S3.words[3].found.includes("weak_syllable_deletion") && !proc(S3, "weak_syllable_deletion"));
check("a word-level rejection is recorded once", S3.words[3].rejected.length === 1 && S3.words[3].rejected[0].row === null);

const S4 = E.analyzeSample(sample, new Set([E.labelId(cat, ri, "other_sub")]));
check("other substitution cannot be rejected", JSON.stringify(S4.procs) === JSON.stringify(base.procs));

const edited = sample.map((l, i) => i === 0 ? L("cat", "kæt", "dæt") : l);
const S5 = E.analyzeSample(edited, new Set([idCat]));
check("editing the line drops its rejection", S5.rejected === 0 && S5.words[0].found.includes("velar_fronting"));

const S6 = E.analyzeSample(sample, new Set([idCat, E.labelId(base.words[1], base.words[1].rows.findIndex(r => r.procs.includes("velar_fronting")), "velar_fronting")]));
check("rejecting every velar-fronting label removes the process", !proc(S6, "velar_fronting") && S6.rejected === 2);

// ---- typed apostrophes read as stress -------------------------------------------------------
for (const q of ["'", "’"]) {
  const w = E.analyzeWord("", `bə${q}nænə`, `${q}nænə`);
  check(`${q} is read as primary stress (no unrecognized symbols)`, w.unknown.length === 0 && w.stressKnown, w.unknown.join(" "));
  check(`with ${q} for stress, banana → nana is weak syllable deletion from the marks, not an estimate`,
    w.found.includes("weak_syllable_deletion") && !w.wsdEstimated);
}
check("' and ˈ give the same analysis", JSON.stringify(E.analyzeWord("", "'dɑli'haʊs", "'dɑli'haʊ").found) === JSON.stringify(E.analyzeWord("", "ˈdɑliˈhaʊs", "ˈdɑliˈhaʊ").found));

// ---- vowel counts agree with PVC; distortions are counted over consonants and vowels -------
{
  const T = [L("spoon", "spun", "pun"), L("spoon2", "spun", "buːn"), L("rabbit", "ˈɹæbɪt", "ˈwæbɪt"), L("cup", "kʌp", "tʌp"),
             L("sun", "sʌn", "tun"), L("cat", "kæt", "dæ"), L("truck", "tɹʌk", "twʌt"), L("edge", "ˈdɑliˈhaʊs", "ˈd͡zpʎiˈʔaʊʔ")];
  const S = E.analyzeSample(T), P = k => S.procs.find(p => p.key === k);
  check("vowel-error opportunities equal PVC's target vowels (a diphthong is one vowel)", P("vowel_error").of === S.vowels && S.vowels === 11, `${P("vowel_error").of} vs ${S.vowels}`);
  check("a vowel distortion is counted over consonants and vowels", P("distortion").n === 1 && P("distortion").of === S.consonants + S.vowels, `${P("distortion").n}/${P("distortion").of}`);
  const w = E.analyzeWord("", "haʊs", "hɔɪs");
  check("a diphthong whose nucleus and offglide both change is one vowel error", w.found.filter(k => k === "vowel_error").length === 1, w.found.join(","));
}

// ---- PhonoTally's own scoring tables agree with the NEFS library -----------------------------
for (const [b] of nefs.TABLE) {
  const f = nefs.features(b);
  if (f.region !== "vowel") continue;
  const v = E.vowelFeats(b);
  check(`vowel 0x${b.toString(16)} (${nefs.TABLE.get(b)}): height, backness and rounding match the library`,
    v.height === f.height && v.front === f.backness && v.round === f.rounded, JSON.stringify([v, f]));
}
check("ɥ is labial-palatal (spec §4), as the library says", E.place(0x2A) === "labial-palatal", E.place(0x2A));
check("the engine uses the library's table", Object.keys(E.NEFS_TABLE).length === nefs.TABLE.size && nefs.VERSION === "1.0.1");

// ---- untied affricates and w ------------------------------------------------------------------
{
  const f = (t, p) => E.analyzeWord("", t, p).found.join();
  for (const [t, u, tied] of [["tʃɛɹ", "tsɛɹ", "t͡sɛɹ"], ["mætʃɪz", "mætsɪz", "mæt͡sɪz"], ["dʒʌmp", "dzʌmp", "d͡zʌmp"], ["wɑtʃ", "wɑts", "wɑt͡s"], ["tʃæts", "tsæts", "t͡sæts"]]) {
    check(`/${t}/ → [${u}] scores the same as [${tied}]`, f(t, u) === f(t, tied) && f(t, u) === "palatal_fronting", f(t, u));
    check(`[${u}] is marked as read with a tie`, E.analyzeWord("", t, u).tied.length === 1);
  }
  check("a dot keeps two sounds: chair → [t.sɛɹ]", f("tʃɛɹ", "t.sɛɹ").includes("epenthesis"));
  check("cats stays a cluster", f("kæts", "kæts") === "" && E.analyzeWord("", "kæts", "tæts").tied.length === 0);
  check("a real added s is still epenthesis: chat → [tæts]", f("tʃæt", "tæts").includes("epenthesis") && E.analyzeWord("", "tʃæt", "tæts").tied.length === 0);
  check("the word keeps the examiner's own spelling", E.analyzeWord("", "tʃɛɹ", "tsɛɹ").pIPA === "tsɛɹ");
  check("wipe → [baɪp] is not assimilation", !f("waɪp", "baɪp").includes("assimilation"), f("waɪp", "baɪp"));
  check("w is labial-velar and ɥ an approximant in the library", E.place(0x19) === "labial-velar" && nefs.phonemeClass(0x2A) === "approximant");
}
check("the page contacts no other server for fonts", !/fonts\.(googleapis|gstatic)/.test(html));

// ---- CSV export -------------------------------------------------------------------------------
const csv = E.wordCSV(E.analyzeSample([...sample, L("sun", "sʌn", "NR")], new Set([idCat])));
const rows = csv.replace(/^\ufeff/, "").trim().split("\r\n");
check("CSV starts with a UTF-8 byte-order mark (Excel reads IPA correctly)", csv.startsWith("\ufeff"));
check("CSV has a header, one row per word and the no-response item", rows.length === 1 + sample.length + 1, String(rows.length));
const head = rows[0].split(",");
check("CSV header names the distance columns", head.includes("feature_distance") && head.includes("aptct_distance"));
const catRow = rows[1];
check("CSV records the rejected label", catRow.includes("Velar fronting") && head.indexOf("rejected_by_examiner") > -1, catRow);
check("CSV keeps IPA intact", catRow.includes("kæt") && catRow.includes("tæt"));
check("CSV marks the no-response item", rows[rows.length - 1].includes("no response"));
check("CSV quotes cells with commas", E.csvCell("a, b") === '"a, b"');
check("CSV defuses formulas", E.csvCell("=1+1") === "'=1+1" && E.csvCell("@x") === "'@x");

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
