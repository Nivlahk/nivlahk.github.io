// Spec v4.2 checks for PhonoTally: affricate bytes, prosody bytes, and no change in any analysis.
// Run from the PHONOTALLY folder:   node tests/nefs42.test.mjs [path/to/older/index.html]
// With an older copy, every example word and every word in the affricate bank below is analysed
// by both engines and the results must match exactly.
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
  const end = html.indexOf("\nconst ta = document.getElementById");
  if (start < 0 || end < 0) throw new Error(`could not find the engine in ${file}`);
  return vm.runInNewContext(html.slice(start, end) + "\n;({ analyzeWord, analyzeSample, toBytes, EXAMPLES, EXAMPLE, NEFS_TABLE });", { nefs });
}
const E = loadEngine(join(here, "..", "index.html"));
let pass = 0, fail = 0;
const check = (name, cond, detail = "") => { if (cond) pass++; else { fail++; console.log(`FAIL  ${name}${detail ? "  — " + detail : ""}`); } };
const hex = ipa => E.toBytes(ipa).bytes.map(x => typeof x === "number" ? x.toString(16).padStart(2, "0") : x === "break" ? "|" : "[" + x.aff.map(b => b.toString(16)).join(" ") + "]").join(" ");

// ---- the byte stream follows spec v4.2 -----------------------------------------------------
for (const [ipa, want] of [["tʃ", "53"], ["t͡ʃ", "53"], ["ʧ", "53"], ["t̠ʃ", "53"], ["dʒ", "52"], ["d͡ʒ", "52"], ["ʤ", "52"],
                           ["p͡f", "23"], ["b͡v", "22"], ["t̪͡θ", "33"], ["d̪͡ð", "32"],
                           ["pf", "13 21"], ["ts", "43 41"], ["t͡s", "[43 41]"], ["ʦ", "[43 41]"], ["nʌt.ʃɛl", "48 e6 43 | 51 a6 4a"]])
  check(`/${ipa}/ encodes as ${want}`, hex(ipa) === want, hex(ipa));
const T = E.NEFS_TABLE;
check("0xF3 is ↘ global fall", T[0xF3] === "↘", T[0xF3]);
check("0xFF is ꜜ downstep", T[0xFF] === "ꜜ", T[0xFF]);
check("0xF0 is ↗ global rise", T[0xF0] === "↗", T[0xF0]);
check("0x64 is ᶑ", T[0x64] === "ᶑ", T[0x64]);
check("0x53 is t͡ʃ", T[0x53] === "t͡ʃ", T[0x53]);
check("0x8E is ˠ (NEFS 1.0)", T[0x8E] === "ˠ" && T[0xD1] === undefined, T[0x8E]);
check("coda velarised l is accepted: /bɔl/ → [bɔɫ]", E.analyzeWord("", "bɔl", "bɔɫ").found.length === 0, E.analyzeWord("", "bɔl", "bɔɫ").found.join(","));
check("0xC3 is ʔ", T[0xC3] === "ʔ" && T[0xC2] === undefined, T[0xC3]);
check("/bʌt/ → [bʌʔ] is glottal replacement", E.analyzeWord("", "bʌt", "bʌʔ").found.includes("glottal_replacement"));

// ---- affricate processes ------------------------------------------------------------------
const W = (t, p) => E.analyzeWord("", t, p);
const has = (w, k) => w.found.includes(k);
for (const [t, p, k] of [["tʃɛɹ", "ʃɛɹ", "deaffrication"], ["dʒʌmp", "dʌmp", "stopping"], ["tʃɛɹ", "tsɛɹ", "palatal_fronting"],
                         ["dʒæm", "ɡæm", "backing"], ["wɑtʃ", "wɑt", "stopping"], ["ʃu", "tʃu", "affrication"],
                         ["ˈpit͡sə", "ˈpitə", "stopping"]])
  { const w = W(t, p); check(`/${t}/ → [${p}] is ${k}`, has(w, k), w.found.join(",") || "nothing found"); }
check("/tʃɛɹ/ has 2 consonants", W("tʃɛɹ", "tʃɛɹ").consonants === 2);
check("/tʃɛɹ/ → [tʃɛɹ] is correct", W("tʃɛɹ", "tʃɛɹ").found.length === 0);

// ---- no analysis changes against an older copy ---------------------------------------------
const BANK = `chair	tʃɛɹ	ʃɛɹ
chair	tʃɛɹ	tsɛɹ
chair	tʃɛɹ	tɛɹ
chair	tʃɛɹ	sɛɹ
jump	dʒʌmp	dʌmp
jump	dʒʌmp	zʌmp
jump	dʒʌmp	ʒʌmp
jam	dʒæm	ɡæm
jam	dʒæm	dzæm
watch	wɑtʃ	wɑt
watch	wɑtʃ	wɑʃ
watch	wɑtʃ	wɑ
cheese	tʃiz	tiz
cheese	tʃiz	ʃiz
juice	dʒus	dus
juice	dʒus	zus
orange	ˈɔɹɪndʒ	ˈɔwɪnz
orange	ˈɔɹɪndʒ	ˈɔɹɪn
teacher	ˈtitʃɚ	ˈtitɚ
teacher	ˈtitʃɚ	ˈtisɚ
giraffe	dʒəˈɹæf	dəˈwæf
church	tʃɝtʃ	tɝt
bridge	bɹɪdʒ	bwɪd
pajamas	pəˈdʒɑməz	pəˈdɑməz
kitchen	ˈkɪtʃən	ˈtɪtən
shoe	ʃu	tʃu
sun	sʌn	tʃʌn
fish	fɪʃ	fɪtʃ
pizza	ˈpit͡sə	ˈpitə
pizza	ˈpit͡sə	ˈpisə
pizza	ˈpitsə	ˈpitə
nutshell	ˈnʌt.ʃɛl	ˈnʌʃɛl
nutshell	ˈnʌt.ʃɛl	ˈnʌtʃɛl
cats	kæts	kæt
chips	tʃɪps	ʃɪps
jello	ˈdʒɛloʊ	ˈjɛloʊ
lunch	lʌntʃ	wʌnʃ
catch	kætʃ	tæt
edge	ɛdʒ	ɛd
witch	wɪtʃ	wɪt͡s`;
const other = process.argv[2] ? loadEngine(process.argv[2]) : null;
if (other) {
  // "rejected" is the clinician-review field (always empty here, since no labels are rejected);
  // copies from before it existed lack it, so it is left out of the comparison
  const strip = o => JSON.stringify(o, (k, v) => k === "byte" || k === "rejected" ? undefined : v);
  const parse = s => s.split("\n").map(l => l.split("\t")).map(([gloss, target, produced]) => ({ gloss, target, produced }));
  const lines = [BANK, E.EXAMPLE, ...Object.values(E.EXAMPLES).map(x => x.words).filter(Boolean)].join("\n");
  let same = 0, diff = 0;
  for (const { gloss, target, produced } of parse(lines)) {
    const a = strip(E.analyzeWord(gloss, target, produced)), b = strip(other.analyzeWord(gloss, target, produced));
    if (a === b) same++; else { diff++; console.log(`DIFF  /${target}/ → [${produced}]\n  new ${E.analyzeWord(gloss, target, produced).found}\n  old ${other.analyzeWord(gloss, target, produced).found}`); }
  }
  for (const words of [E.EXAMPLE, ...Object.values(E.EXAMPLES).map(x => x.words).filter(Boolean)]) {
    const a = strip(E.analyzeSample(parse(words))), b = strip(other.analyzeSample(parse(words)));
    if (a === b) same++; else { diff++; console.log("DIFF  a whole example sample"); }
  }
  check(`every word and sample analysed the same as ${process.argv[2]}`, diff === 0, `${diff} differ`);
  console.log(`compared ${same + diff} words and samples with the older copy: ${same} identical`);
}
console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
