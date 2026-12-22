// Regression tests for the PhonoTally analysis engine.
// Run from the PHONOTALLY folder:   node tests/engine.test.mjs
// Optional: compare example PCCs with another copy:   node tests/engine.test.mjs path/to/other/index.html
// The engine is read straight out of index.html, so there is nothing to build.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";
// the page imports the NEFS library (../NEFS/js/nefs.mjs); the engine runs with the same copy
import * as nefs from "../../NEFS/js/nefs.mjs";

const here = dirname(fileURLToPath(import.meta.url));

function loadEngine(file) {
  const html = readFileSync(file, "utf8");
  const start = html.indexOf("const NEFS_TABLE");
  const end = html.indexOf("\nconst ta = document.getElementById");   // the engine ends where the page code starts
  if (start < 0 || end < 0) throw new Error(`could not find the engine in ${file}`);
  return vm.runInNewContext(html.slice(start, end) + "\n;({ analyzeWord, analyzeSample, EXAMPLES, EXAMPLE });", { nefs });
}

const E = loadEngine(join(here, "..", "index.html"));
const W = (t, p) => E.analyzeWord("", t, p);
const nucleusCount = ipa => W(ipa, ipa).vowels;

let pass = 0, fail = 0;
function check(name, cond, detail = "") {
  if (cond) pass++;
  else { fail++; console.log(`FAIL  ${name}${detail ? "  — " + detail : ""}`); }
}
const has = (w, k) => w.found.includes(k);

// ---- affricates vs clusters -------------------------------------------------------------
for (const [t, p] of [["kæts", "kæt"], ["kɪdz", "kɪd"], ["bɛdz", "bɛd"], ["hæts", "hæt"]]) {
  const w = W(t, p);
  check(`/${t}/ → [${p}] is cluster reduction`, has(w, "cluster_reduction") && !has(w, "stopping"), w.found.join(","));
  check(`/${t}/ has 3 consonants`, w.consonants === 3, String(w.consonants));
}
check("tied t͡s is an affricate: /ˈpit͡sə/ → [ˈpitə] is stopping", has(W("ˈpit͡sə", "ˈpitə"), "stopping"));
check("ligature ʦ is an affricate: /ˈpiʦə/ → [ˈpitə] is stopping", has(W("ˈpiʦə", "ˈpitə"), "stopping"));
check("untied tʃ is an affricate: /tʃɛɹ/ → [ʃɛɹ] is deaffrication", has(W("tʃɛɹ", "ʃɛɹ"), "deaffrication"));
check("/tʃɛɹ/ has 2 consonants", W("tʃɛɹ", "tʃɛɹ").consonants === 2);
check("dot splits t.ʃ: /ˈnʌt.ʃɛl/ has 4 consonants", W("ˈnʌt.ʃɛl", "ˈnʌt.ʃɛl").consonants === 4);
check("/ˈnʌt.ʃɛl/ → [ˈnʌʃɛl] is not deaffrication", !has(W("ˈnʌt.ʃɛl", "ˈnʌʃɛl"), "deaffrication"));

// ---- syllables: diphthongs vs two vowels in a row ----------------------------------------
for (const [ipa, n] of [["ˈlaɪən", 2], ["piˈænoʊ", 3], ["ˈvɪdioʊ", 3], ["ˈɹuɪn", 2], ["kaɪt", 1], ["boʊt", 1], ["bɔɪ", 1],
                        ["keɪk", 1], ["haʊs", 1], ["ˈtɛləˌfoʊn", 3], ["bəˈnænə", 3], ["ˈjɛloʊ", 2]])
  check(`/${ipa}/ has ${n} vowel${n > 1 ? "s" : ""}`, nucleusCount(ipa) === n, String(nucleusCount(ipa)));
check("/ˈlaɪən/ → [ˈlaɪn] is weak syllable deletion", has(W("ˈlaɪən", "ˈlaɪn"), "weak_syllable_deletion"));
check("/ˈlaɪən/ → [ˈlaɪn] is not diphthong reduction", !has(W("ˈlaɪən", "ˈlaɪn"), "diphthong_reduction"));
check("/kaɪt/ → [kat] is still diphthong reduction", has(W("kaɪt", "kat"), "diphthong_reduction"));
check("/boʊt/ → [bot] is an accepted variant", W("boʊt", "bot").found.length === 0);

// ---- flaps ---------------------------------------------------------------------------------
check("/ˈwɑtɚ/ → [ˈwɑɾɚ] is correct", W("ˈwɑtɚ", "ˈwɑɾɚ").correct === 2);
check("unmarked /wɑtɚ/ → [wɑɾɚ] is correct", W("wɑtɚ", "wɑɾɚ").correct === 2);
check("unmarked /ətæk/ → [əɾæk] is an error", W("ətæk", "əɾæk").correct === 1);
check("marked /əˈtæk/ → [əˈɾæk] is an error", W("əˈtæk", "əˈɾæk").correct === 1);

// ---- processes that already worked (must not regress) --------------------------------------
const procCases = [
  ["kæt", "tæt", "velar_fronting"], ["ɡoʊ", "doʊ", "velar_fronting"], ["ɹɛd", "wɛd", "gliding"],
  ["sʌn", "θʌn", "interdental_lisp"], ["sʌn", "ɬʌn", "lateral_lisp"], ["fɪʃ", "fɪs", "palatal_fronting"],
  ["sʌn", "tʌn", "stopping"], ["dɔɡ", "dɔ", "fcd"], ["stɑp", "tɑp", "cluster_reduction"], ["bɛd", "bɛt", "final_devoicing"],
  ["spun", "fun", "coalescence"], ["sneɪk", "neɪks", "metathesis"], ["dʌk", "ɡʌk", "assimilation"],
  ["bəˈnænə", "ˈnænə", "weak_syllable_deletion"], ["θʌm", "fʌm", "th_fronting"], ["dʒʌmp", "dʌmp", "stopping"],
];
for (const [t, p, k] of procCases) { const w = W(t, p); check(`/${t}/ → [${p}] is ${k}`, has(w, k), w.found.join(",") || "nothing found"); }
check("/ˈbʌtn̩/ → [ˈbʌʔn̩] is an accepted variant", W("ˈbʌtn̩", "ˈbʌʔn̩").found.length === 0);
check("/kɑɹ/ → [kɑɚ] is an accepted variant", W("kɑɹ", "kɑɚ").found.length === 0);
check("/kɑt/ → [kɔt] is an accepted variant", W("kɑt", "kɔt").found.length === 0);

console.log(`\n${pass} passed, ${fail} failed`);

// ---- example samples: PCC, so a change in the numbers is visible --------------------------
const parse = s => s.split("\n").map(l => l.split("\t")).map(([gloss, target, produced]) => ({ gloss, target, produced }));
const samples = { default: E.EXAMPLE, ...Object.fromEntries(Object.entries(E.EXAMPLES).filter(([, x]) => x.words).map(([k, x]) => [k, x.words])) };
const other = process.argv[2] ? loadEngine(process.argv[2]) : null;
console.log("\nExample samples (PCC, severity)" + (other ? "   this copy  |  " + process.argv[2] : ""));
for (const [k, txt] of Object.entries(samples)) {
  const S = E.analyzeSample(parse(txt));
  let line = `  ${k.padEnd(9)} ${S.pcc.toFixed(1).padStart(5)}%  ${S.severity.padEnd(16)} ${S.correct}/${S.consonants} consonants, PVC ${S.pvc.toFixed(1)}%`;
  if (other) { const O = other.analyzeSample(parse(txt)); line += `   |  ${O.pcc.toFixed(1)}% ${O.severity}, ${O.correct}/${O.consonants}, PVC ${O.pvc.toFixed(1)}%`; }
  console.log(line);
}
process.exitCode = fail ? 1 : 0;
