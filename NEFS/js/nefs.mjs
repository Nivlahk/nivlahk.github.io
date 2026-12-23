// NEFS 1.0 in JavaScript: a phoneme data type, one byte per sound with its features in the bits.
//
// A port of the Python reference implementation (src/nefs/_core.py) with no dependencies. It runs
// in browsers, Node 18+, Deno and Bun. Conformance: it reproduces every field of
// spec/conformance/nefs-1.0-vectors.json (run `npm test` in this folder). Where this file and the
// specification (spec/NEFS_Specification_1_0.md) disagree, the specification wins.
//
//   import * as nefs from "nefs";
//   nefs.toHex(nefs.encode("ˈtʃɝtʃ"))      // "0053c60853"
//   nefs.decode(nefs.fromHex("0053c60853")) // "ˈt͡ʃɜ˞t͡ʃ"
//   nefs.features(0x53).class               // "affricate"
//
// Bytes are Uint8Arrays (any array of numbers is accepted as input). Positions in encodeReport
// count Unicode code points of the canonicalised string, as in the reference implementation.

export const VERSION = "1.0.1";
export const SPEC_VERSION = "1.0.1";

// ---- the frozen 1.0 table (spec §2) -----------------------------------------------------------
const RAW = {
  // Diacritic column 0x0_
  0x00: "\u02C8", 0x01: "\u0318", 0x02: "\u02CC", 0x03: "\u0319", 0x04: "\u031D", 0x05: "\u031E", 0x06: "\u031F", 0x07: "\u0320",
  0x08: "\u02DE", 0x09: "\u0308", 0x0A: "\u0324", 0x0B: "\u0330", 0x0C: "\u032C", 0x0D: "\u0325", 0x0E: "\u031A", 0x0F: " ",
  // Bilabial 0x1_
  0x10: "\u03B2", 0x11: "\u0278", 0x12: "b", 0x13: "p", 0x14: "\u0253", 0x15: "\u0298", 0x17: "\u028D", 0x18: "m",
  0x19: "w", 0x1B: "\u0299", 0x1E: "\u02B7", 0x1F: ".",
  // Labiodental 0x2_
  0x20: "v", 0x21: "f", 0x22: "b\u0361v", 0x23: "p\u0361f", 0x28: "\u0271", 0x29: "\u028B", 0x2A: "\u0265", 0x2C: "\u2C71", 0x2E: "\u033C",
  // Dental 0x3_
  0x30: "\u00F0", 0x31: "\u03B8", 0x32: "d\u032A\u0361\u00F0", 0x33: "t\u032A\u0361\u03B8", 0x35: "\u01C0", 0x3E: "\u032A", 0x3F: "\u0306",
  // Alveolar 0x4_
  0x40: "z", 0x41: "s", 0x42: "d", 0x43: "t", 0x44: "\u0257", 0x45: "\u01C1", 0x46: "\u026E", 0x47: "\u026C",
  0x48: "n", 0x49: "\u0279", 0x4A: "l", 0x4B: "r", 0x4C: "\u027E", 0x4D: "\u027A", 0x4E: "\u033A", 0x4F: "\u02D0",
  // Post-alveolar 0x5_ (rows 6-7: alveolo-palatal ʑ ɕ)
  0x50: "\u0292", 0x51: "\u0283", 0x52: "d\u0361\u0292", 0x53: "t\u0361\u0283", 0x55: "\u01C3", 0x56: "\u0291", 0x57: "\u0255",
  0x5E: "\u0303", 0x5F: "\u02E5",
  // Retroflex 0x6_
  0x60: "\u0290", 0x61: "\u0282", 0x62: "\u0256", 0x63: "\u0288", 0x64: "\u1D91", 0x68: "\u0273", 0x69: "\u027B", 0x6A: "\u026D",
  0x6C: "\u027D", 0x6E: "\u0339", 0x6F: "\u02E6",
  // Palatal 0x7_
  0x70: "\u029D", 0x71: "\u00E7", 0x72: "\u025F", 0x73: "c", 0x74: "\u0284", 0x75: "\u01C2", 0x77: "\u0267", 0x78: "\u0272",
  0x79: "j", 0x7A: "\u028E", 0x7E: "\u02B2", 0x7F: "\u02E7",
  // Velar 0x8_
  0x80: "\u0263", 0x81: "x", 0x82: "\u0261", 0x83: "k", 0x84: "\u0260", 0x88: "\u014B", 0x89: "\u0270", 0x8A: "\u029F",
  0x8E: "\u02E0", 0x8F: "\u02E8",
  // Uvular 0x9_
  0x90: "\u0281", 0x91: "\u03C7", 0x92: "\u0262", 0x93: "q", 0x94: "\u029B", 0x98: "\u0274", 0x9B: "\u0280", 0x9E: "\u031C", 0x9F: "\u02E9",
  // Pharyngeal 0xA_
  0xA0: "\u0295", 0xA1: "\u0127", 0xA4: "i", 0xA5: "e", 0xA6: "\u025B", 0xA7: "a", 0xA8: "\u026A", 0xA9: "0",
  0xAA: "A", 0xAB: "D\u266F", 0xAD: "Mk", 0xAE: "\u02E4", 0xAF: "\u02E9\u02E5",
  // Epiglottal 0xB_
  0xB0: "\u02A2", 0xB1: "\u029C", 0xB3: "\u02A1", 0xB4: "y", 0xB5: "\u00F8", 0xB6: "\u0153", 0xB7: "\u0276", 0xB8: "\u028F",
  0xB9: "1", 0xBA: "A\u266F", 0xBB: "E", 0xBD: "Au", 0xBE: "\u02BC", 0xBF: "\u02E5\u02E9",
  // Glottal 0xC_
  0xC0: "\u0266", 0xC1: "h", 0xC3: "\u0294", 0xC4: "\u0268", 0xC5: "\u0258", 0xC6: "\u025C", 0xC7: "\u00E4", 0xC8: "\u00E6",
  0xC9: "2", 0xCA: "B", 0xCB: "F", 0xCD: "Vc", 0xCE: "\u02C0", 0xCF: "\u02E6\u02E5",
  // Column 0xD_ (0xD0-0xD3: modifiers II)
  0xD0: "\u02B1", 0xD2: "\u0348", 0xD3: "\u0349", 0xD4: "\u0289", 0xD5: "\u0275", 0xD6: "\u025E", 0xD7: "\u0252\u0308",
  0xD8: "\u0250", 0xD9: "3", 0xDA: "C", 0xDB: "F\u266F", 0xDD: "Ef", 0xDE: "\u02B0", 0xDF: "\u02E9\u02E8",
  // Column 0xE_ (0xE0-0xE2: syllabicity and half-length)
  0xE0: "\u0329", 0xE1: "\u032F", 0xE2: "\u02D1", 0xE3: "\uA71B", 0xE4: "\u026F", 0xE5: "\u0264", 0xE6: "\u028C", 0xE7: "\u0251",
  0xE8: "\u028A", 0xE9: "4", 0xEA: "C\u266F", 0xEB: "G", 0xEE: "\u033D", 0xEF: "\u02E7\u02E6\u02E7",
  // Column 0xF_
  0xF0: "\u2197", 0xF1: "\u2016", 0xF2: "|", 0xF3: "\u2198", 0xF4: "u", 0xF5: "o", 0xF6: "\u0254", 0xF7: "\u0252",
  0xF8: "\u0259", 0xF9: "5", 0xFA: "D", 0xFB: "G\u266F", 0xFE: "\u033B", 0xFF: "\uA71C",
};
/** Every assigned byte and its IPA spelling: a Map from byte value to string (194 entries). */
export const TABLE = new Map(Object.entries(RAW).map(([k, v]) => [Number(k), v]));

// ---- input canonicalisation (spec §10.1) ---------------------------------------------------
export const TIE = "\u0361";
// applied in this order, as in the reference implementation
const CANONICAL = [
  ["\u035C", TIE],                                    // tie below = tie above
  ["\u0236", "c\u031F"], ["\u0221", "\u025F\u031F"], ["\u0235", "\u0272\u031F"], ["\u0234", "\u028E\u031F"],   // ȶ ȡ ȵ ȴ
  ["\u02A8", "t" + TIE + "\u0255"], ["\u02A5", "d" + TIE + "\u0291"],   // ʨ ʥ
  ["\u02A6", "t" + TIE + "s"], ["\u02A3", "d" + TIE + "z"],             // ʦ ʣ
  ["\u02A7", "t" + TIE + "\u0283"], ["\u02A4", "d" + TIE + "\u0292"],   // ʧ ʤ
  ["\u030A", "\u0325"],                                // ring above = ring below
  ["\u030D", "\u0329"],                                // syllabic above = syllabic below
  ["g", "\u0261"],                                     // ASCII g = IPA ɡ
  ["\u0286", "\u0283\u02B2"], ["\u0293", "\u0292\u02B2"],   // ʆ ʓ (withdrawn)
  ["\u026B", "l\u02E0"],                               // ɫ -> lˠ
  ["\u025A", "\u0259\u02DE"], ["\u025D", "\u025C\u02DE"],   // ɚ ɝ
  ["\u2193", "\uA71C"], ["\u2191", "\uA71B"],          // ↓ ↑ -> ꜜ ꜛ
  ["\u1DA3", "\u02B7\u02B2"],                          // ᶣ -> ʷʲ
  ["R", "r"],                                          // unspecified rhotic
];
const AFFRICATE_SPELLINGS = [
  ["t\u0320\u0283", "t" + TIE + "\u0283"], ["d\u0320\u0292", "d" + TIE + "\u0292"],
  ["t\u0283", "t" + TIE + "\u0283"], ["d\u0292", "d" + TIE + "\u0292"],
];
// The reference implementation's whitespace is Python's (str.isspace); use exactly that set.
const WS = "\t\n\u000B\u000C\r\u001C\u001D\u001E\u001F \u0085\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000";
const WS_RUN = new RegExp(`[${WS}]+`, "g"), WS_EDGES = new RegExp(`^[${WS}]+|[${WS}]+$`, "g");
const strip = s => s.replace(WS_EDGES, "");
const replaceAll = (s, a, b) => s.split(a).join(b);

/** Spec §10.1: NFD, non-IPA or withdrawn symbols to official IPA, tʃ dʒ tied, whitespace collapsed. */
export function canonicalize(ipa) {
  let s = String(ipa).normalize("NFD");
  for (const [k, v] of CANONICAL) s = replaceAll(s, k, v);
  s = s.normalize("NFD");
  for (const [k, v] of AFFRICATE_SPELLINGS) s = replaceAll(s, k, v);
  s = replaceAll(s, TIE + TIE, TIE);
  return strip(s.replace(WS_RUN, " "));
}

const IPA_TO_NEFS = new Map();
for (const [b, ipa] of TABLE) if (ipa) IPA_TO_NEFS.set(ipa.normalize("NFD"), b);
IPA_TO_NEFS.set("g", 0x82);      // ASCII g accepted on input
IPA_TO_NEFS.set("\u0267", 0x77); // ɧ
const MAXLEN = Math.max(...[...IPA_TO_NEFS.keys()].map(k => [...k].length));

// ---- features (spec §3-§5) -----------------------------------------------------------------
/** Affricates with a byte of their own (spec §8.2): byte -> [stop, fricative]. */
export const AFFRICATE_BYTES = new Map([[0x22, [0x12, 0x20]], [0x23, [0x13, 0x21]], [0x32, [0x42, 0x30]],
                                        [0x33, [0x43, 0x31]], [0x52, [0x42, 0x50]], [0x53, [0x43, 0x51]]]);

export function classifyByte(b) {
  if (b === 0x0F) return "silence";
  const low = b & 0x0F, high = b >> 4;
  if (low === 0x0F) return "tone";
  if (low === 0x0E || high === 0x0) return "diacritic";
  if (high >= 0xE && low <= 0x3) return "stress";
  if (high === 0xD && low <= 0x3) return "diacritic";
  if (high >= 0xA && low >= 0xC && low <= 0xD) return "effects";
  if (high >= 0xA && low >= 0x9 && low <= 0xB) return "pitch";
  if (high >= 0xA && low >= 0x4 && low <= 0x8) return "vowel";
  return "consonant";
}
export function isVoiced(b) {
  const region = classifyByte(b);
  if (region === "vowel") return true;
  if (region !== "consonant") return false;
  const low = b & 0x0F;
  return low <= 0x7 ? low % 2 === 0 : true;
}
const ROW_CLASS = ["fricative", "fricative", "stop", "stop", "implosive", "click", "fricative", "fricative",
                   "nasal", "approximant", "lateral", "trill", "tap", "lateral flap", "consonant", "consonant"];
export function phonemeClass(b) {
  const region = classifyByte(b);
  if (region === "vowel") return "vowel";
  if (region !== "consonant") return region;
  if (AFFRICATE_BYTES.has(b)) return "affricate";
  if (b === 0x46 || b === 0x47) return "lateral fricative";
  if (b === 0x2A) return "approximant";          // ɥ sits in the lateral row (spec §4 exception)
  return ROW_CLASS[b & 0x0F];
}
export const place = b => (b >> 4) & 0x0F;
export const manner = b => b & 0x0F;
export const PLACES = ["", "bilabial", "labiodental", "dental", "alveolar", "postalveolar", "retroflex", "palatal",
                       "velar", "uvular", "pharyngeal", "epiglottal", "glottal"];
const PLACE_EXCEPTIONS = new Map([[0x17, "labial-velar"], [0x19, "labial-velar"], [0x77, "palatal-velar"], [0x56, "alveolo-palatal"],
                                  [0x57, "alveolo-palatal"], [0x2A, "labial-palatal"]]);
const ROW8_VOWELS = new Map([[0xA8, ["near-close", "front", false]], [0xB8, ["near-close", "front", true]],
                             [0xC8, ["near-open", "front", false]], [0xD8, ["near-open", "central", false]],
                             [0xE8, ["near-close", "back", true]], [0xF8, ["mid", "central", false]]]);
const HEIGHTS = { 4: "close", 5: "close-mid", 6: "open-mid", 7: "open" };

/** Feature values of one byte, with the spec's exception tables applied (§4, §5). */
export function features(b) {
  const region = classifyByte(b);
  const f = { byte: b, region, class: phonemeClass(b), voiced: isVoiced(b) };
  if (region === "consonant") {
    f.place = PLACE_EXCEPTIONS.get(b) ?? (place(b) < PLACES.length ? PLACES[place(b)] : "?");
    f.sonorant = Boolean(b & 0x08);
    f.affricate = AFFRICATE_BYTES.has(b);
    f.lateral = ((b & 0x0F) === 0xA || (b & 0x0F) === 0xD) && b !== 0x2A || b === 0x46 || b === 0x47;
    if (AFFRICATE_BYTES.has(b)) [f.stop, f.fricative] = AFFRICATE_BYTES.get(b);
  } else if (region === "vowel") {
    let h, back, rd;
    if (ROW8_VOWELS.has(b)) [h, back, rd] = ROW8_VOWELS.get(b);
    else { const hp = (b >> 4) - 0xA; h = HEIGHTS[b & 0x0F]; back = ["front", "central", "back"][hp >> 1]; rd = Boolean(hp & 1); }
    Object.assign(f, { height: h, backness: back, rounded: rd });
  }
  return f;
}

// ---- structure layer (spec §3 roles, §8 structure, §9 canonical form and validity) -----------
export const LENGTH_MARKS = [0x3F, 0xE2, 0x4F];
export const STRESS = [0x00, 0x02];
export const SEPARATOR = 0x1F;
export const TONES = Array.from({ length: 15 }, (_, i) => 0x5F + 0x10 * i).filter(x => x < 0xF0);
export const STEPS = [0xE3, 0xFF];
export const INTONATION = [0xF0, 0xF3];
const WORD_ENDS = [0x0F, 0xF1, 0xF2], GROUP_ENDS = [0xF1, 0xF2];
const SYLLABIC = 0xE0, NON_SYLLABIC = 0xE1;
const PREFIX_RANK = new Map([...INTONATION.map(b => [b, 0]), ...STRESS.map(b => [b, 1]), ...STEPS.map(b => [b, 2]),
                             [SEPARATOR, 3], ...TONES.map(b => [b, 3])]);
const has = (arr, x) => arr.includes(x);

/** Structural role of a byte (spec §3): base, postfix, prefix, boundary, pitch_digit, pitch_note, effect or free. */
export function role(b) {
  if (!TABLE.has(b)) return "free";
  if (PREFIX_RANK.has(b)) return "prefix";
  if (has(WORD_ENDS, b)) return "boundary";
  if (has(LENGTH_MARKS, b) || b === SYLLABIC || b === NON_SYLLABIC || b === 0xE2) return "postfix";
  const c = classifyByte(b);
  if (c === "consonant" || c === "vowel") return "base";
  if (c === "diacritic") return "postfix";
  if (c === "effects") return "effect";
  if (c === "pitch") return (b & 0x0F) === 0x9 ? "pitch_digit" : "pitch_note";
  return "free";
}

function segments(b) {                       // [start, end (exclusive), base]
  const segs = [];
  let i = 0;
  while (i < b.length) {
    if (role(b[i]) === "base") {
      let j = i + 1;
      while (j < b.length && role(b[j]) === "postfix") j++;
      segs.push([i, j, b[i]]); i = j;
    } else i++;
  }
  return segs;
}
function isNuclear(b, seg) {
  const [i, j, base] = seg;
  if (classifyByte(base) === "vowel") return true;
  return b.slice(i + 1, j).includes(SYLLABIC);
}
function syllableStarts(b) {
  const segs = segments(b), starts = [];
  let k = 0;
  while (k < segs.length) {
    const [i, , base] = segs[k];
    if (!isNuclear(b, segs[k])) { k++; continue; }
    const runStart = i;
    while (k + 1 < segs.length && segs[k + 1][0] === segs[k][1] && isNuclear(b, segs[k + 1])
           && classifyByte(segs[k + 1][2]) === "vowel" && classifyByte(base) === "vowel") k++;
    const onset = [];
    let m = segs.findIndex(s => s[0] === runStart) - 1;
    while (m >= 0 && segs[m][1] === (onset.length ? onset[onset.length - 1][0] : runStart) && !isNuclear(b, segs[m])) {
      onset.push(segs[m]); m--;
    }
    const first = onset.length ? onset[onset.length - 1][0] : runStart;
    const before = m >= 0 ? b.slice(segs[m][1], first) : b.slice(0, first);
    const explicit = before.some(x => role(x) === "prefix" || has(WORD_ENDS, x));
    starts.push(!explicit && m >= 0 && isNuclear(b, segs[m]) && onset.length ? onset[0][0] : first);
    k++;
  }
  return starts;
}

const toArray = seq => Array.from(seq, Number);

/** Spec §9.1 canonical form of a byte sequence. */
export function canonicalBytes(seq) {
  let b = toArray(seq), out = [];
  for (const x of b) {                                                       // rule 5
    const prev = out[out.length - 1];
    if (out.length && ((prev === 0x43 && x === 0x51) || (prev === 0x42 && x === 0x50))) out[out.length - 1] = x === 0x51 ? 0x53 : 0x52;
    else out.push(x);
  }
  b = out; out = [];
  let i = 0;
  while (i < b.length) {                                                     // rules 1 and 2
    const r = role(b[i]);
    if (r === "base") {
      let j = i + 1;
      while (j < b.length && role(b[j]) === "postfix") j++;
      const mods = b.slice(i + 1, j).sort((x, y) => (has(LENGTH_MARKS, x) - has(LENGTH_MARKS, y)) || x - y);
      out.push(b[i], ...mods); i = j;
    } else if (r === "prefix") {
      let j = i;
      while (j < b.length && role(b[j]) === "prefix") j++;
      let run = b.slice(i, j);
      if (run.includes(SEPARATOR) && run.some(x => has(TONES, x) || has(STRESS, x))) run = run.filter(x => x !== SEPARATOR);
      if (run.filter(x => x === SEPARATOR).length > 1) { const first = run.indexOf(SEPARATOR); run = run.filter((x, n) => x !== SEPARATOR || n === first); }
      out.push(...run.sort((x, y) => PREFIX_RANK.get(x) - PREFIX_RANK.get(y)));   // stable
      i = j;
    } else { out.push(b[i]); i++; }
  }
  b = out; i = 0;
  while (i + 2 < b.length) {                                                 // rule 3
    if (role(b[i]) === "pitch_digit" && ["pitch_digit", "pitch_note"].includes(role(b[i + 1])) && has(STRESS, b[i + 2])) {
      [b[i], b[i + 1], b[i + 2]] = [b[i + 2], b[i], b[i + 1]]; i += 3;
    } else i++;
  }
  out = [];                                                                  // rule 4
  for (const x of b) {
    const last = out[out.length - 1];
    if (x === 0x0F && (!out.length || last === 0x0F)) continue;
    if (x === SEPARATOR && (!out.length || has(WORD_ENDS, last))) continue;
    if (has(WORD_ENDS, x) && out.length && last === SEPARATOR) out.pop();
    out.push(x);
  }
  while (out.length && (out[out.length - 1] === 0x0F || out[out.length - 1] === SEPARATOR)) out.pop();
  return Uint8Array.from(out);
}

const hex2 = x => x.toString(16).toUpperCase().padStart(2, "0");

/** Spec §9.3: every invalid spot, as [byteIndex, code, explanation], sorted. Empty when valid. */
export function validate(seq) {
  const b = toArray(seq), roles = b.map(role), issues = [];
  const nuclear = new Array(b.length).fill(false);
  for (const seg of segments(b)) nuclear[seg[0]] = isNuclear(b, seg);
  let seenBase = false, segMods = null;
  b.forEach((x, i) => {
    const r = roles[i];
    if (r === "free") { issues.push([i, "E_FREE", `0x${hex2(x)} has no assignment`]); segMods = null; }
    else if (r === "base") { seenBase = true; segMods = new Set(); }
    else if (r === "postfix") {
      if (segMods === null) {
        issues.push(seenBase ? [i, "E_SPLIT", `modifier 0x${hex2(x)} is cut off from its sound by the byte before it`]
                             : [i, "E_ORPHAN", `modifier 0x${hex2(x)} has no sound before it in its word`]);
        return;
      }
      if (segMods.has(x)) issues.push([i, "E_DUP", `modifier 0x${hex2(x)} appears twice on one sound`]);
      segMods.add(x);
    } else { segMods = null; if (has(WORD_ENDS, x)) seenBase = false; }
  });
  let i = 0, afterPair = false;
  while (i < b.length) {
    const r = roles[i];
    if (r === "pitch_digit") {
      if (i + 1 < b.length && ["pitch_digit", "pitch_note"].includes(roles[i + 1])) { i += 2; afterPair = true; continue; }
      issues.push([i, "E_PITCH", "a register digit needs a digit or note after it"]);
    } else if (r === "pitch_note") issues.push([i, "E_PITCH", "a note needs a register digit before it"]);
    else if (r === "effect") {
      if (!afterPair) issues.push([i, "E_EFFECT", "an effect must follow a pitch pair or another effect"]);
      i++; continue;
    }
    afterPair = false; i++;
  }
  const nucleusAfter = (i, stopAt) => {
    for (let k = i + 1; k < b.length; k++) { if (has(stopAt, b[k])) return false; if (nuclear[k]) return true; }
    return false;
  };
  i = 0;
  while (i < b.length) {
    if (roles[i] !== "prefix") { i++; continue; }
    let j = i;
    while (j < b.length && roles[j] === "prefix") j++;
    const run = b.slice(i, j);
    const stops = run.some(x => has(INTONATION, x)) ? GROUP_ENDS : WORD_ENDS;
    if (!nucleusAfter(j - 1, run.every(x => has(INTONATION, x)) ? stops : WORD_ENDS)) {
      for (let k = i; k < j; k++) {
        const x = b[k];
        if (has(STRESS, x)) issues.push([k, "E_STRESS", "a stress mark needs a syllable after it in its word"]);
        else if (has(TONES, x)) issues.push([k, "E_TONE", "a tone needs a syllable after it in its word"]);
        else if (has(STEPS, x)) issues.push([k, "E_TONE", "an up- or downstep needs a syllable after it in its word"]);
        else if (has(INTONATION, x) && !nucleusAfter(k, GROUP_ENDS)) issues.push([k, "E_TONE", "an intonation mark needs a syllable after it in its group"]);
      }
    } else if (run.filter(x => has(STRESS, x)).length > 1) issues.push([i, "E_STRESS", "two stress marks on one syllable"]);
    i = j;
  }
  // sorted(set(...)) as in the reference: by index, then code, then message
  const seen = new Set(), uniq = [];
  for (const t of issues) { const key = t.join("\u0000"); if (!seen.has(key)) { seen.add(key); uniq.push(t); } }
  const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  return uniq.sort((x, y) => x[0] - y[0] || cmp(x[1], y[1]) || cmp(x[2], y[2]));
}

// ---- encoding and decoding (spec §10) -----------------------------------------------------
function* tokens(ipa) {                       // [position (code points), symbol, byte or null]
  const cp = Array.from(ipa);
  let i = 0;
  while (i < cp.length) {
    let found = false;
    for (let len = Math.min(MAXLEN, cp.length - i); len > 0; len--) {
      const sub = cp.slice(i, i + len).join("");
      if (IPA_TO_NEFS.has(sub)) { yield [i, sub, IPA_TO_NEFS.get(sub)]; i += len; found = true; break; }
    }
    if (!found) { yield [i, cp[i], null]; i++; }
  }
}
function tonesToFront(b) {
  b = b.slice();
  let i = 0;
  while (i < b.length) {
    if (!has(TONES, b[i])) { i++; continue; }
    let j = i;
    while (j < b.length && has(TONES, b[j])) j++;
    const run = b.slice(i, j), rest = [...b.slice(0, i), ...b.slice(j)];
    let wordStart = 0;
    for (let k = 0; k < i; k++) if (has(WORD_ENDS, b[k])) wordStart = k + 1;
    const starts = syllableStarts(rest.slice(0, i)).filter(s => s >= wordStart);
    if (!starts.length) { i = j; continue; }
    let p = starts[starts.length - 1];
    while (p > wordStart && role(rest[p - 1]) === "prefix") p--;
    b = [...rest.slice(0, p), ...run, ...rest.slice(p)];
    i = j;
  }
  return b;
}
function tonesToBack(b) {
  const moves = [];
  let i = 0;
  while (i < b.length) {
    if (!has(TONES, b[i])) { i++; continue; }
    let j = i;
    while (j < b.length && has(TONES, b[j])) j++;
    let wordEnd = b.length;
    for (let k = j; k < b.length; k++) if (has(WORD_ENDS, b[k])) { wordEnd = k; break; }
    const starts = [...new Set(syllableStarts(b))].sort((x, y) => x - y);
    const mine = starts.filter(s => s >= j && s < wordEnd);
    if (!mine.length) { moves.push([i, j, b.slice(i, j)]); i = j; continue; }
    const later = starts.filter(s => s > mine[0] && s < wordEnd);
    let end = later.length ? later[0] : wordEnd;
    while (end > j && role(b[end - 1]) === "prefix") end--;
    moves.push([i, end, b.slice(i, j)]);
    i = j;
  }
  return moves;
}

/** IPA to canonical NEFS bytes plus every problem, as [position, symbol, "unmapped" | "tie lost"]. */
export function encodeReport(ipa) {
  const out = [], issues = [];
  for (const [pos, sym, b] of tokens(canonicalize(ipa))) {
    if (b !== null) out.push(b);
    else issues.push([pos, sym, sym === TIE ? "tie lost" : "unmapped"]);
  }
  return { bytes: canonicalBytes(tonesToFront(out)), issues };
}
/** IPA to canonical NEFS bytes. Problems are dropped silently; use encodeReport to see them. */
export const encode = ipa => encodeReport(ipa).bytes;

/** NEFS bytes to IPA, tone letters after their syllable as IPA writes them, plus every invalid spot. */
export function decodeReport(seq) {
  const b = toArray(seq), moves = tonesToBack(b), skip = new Set(), insert = new Map();
  const at = k => { if (!insert.has(k)) insert.set(k, []); return insert.get(k); };
  for (const [i, end, run] of moves) {
    for (let k = i; k < i + run.length; k++) skip.add(k);
    at(end).push(run.map(x => TABLE.get(x)).join(""));
    let wordStart = 0;
    for (let k = 0; k < i; k++) if (has(WORD_ENDS, b[k])) wordStart = k + 1;
    if (i > wordStart && role(b[i - 1]) !== "prefix") {
      const reduced = [...b.slice(0, i), ...b.slice(i + run.length)];
      if (!syllableStarts(reduced).includes(i) && !(i < reduced.length && role(reduced[i]) === "prefix")) at(i).unshift(".");
    }
  }
  const parts = [];
  for (let k = 0; k <= b.length; k++) {
    if (insert.has(k)) parts.push(...insert.get(k));
    if (k === b.length || skip.has(k)) continue;
    const ipa = TABLE.get(b[k]);
    if (ipa !== undefined) parts.push(ipa);
  }
  return { ipa: strip(parts.join("")), invalid: validate(b) };
}
/** NEFS bytes to IPA. Invalid spots are dropped silently; use decodeReport or validate to see them. */
export const decode = seq => decodeReport(seq).ipa;

/** Spec §10.3: the canonical spelling of an IPA string, what decode(encode(s)) gives. */
export const canonicalIPA = ipa => decode(encode(ipa));

/** Spec §10.3: true when encoding reports nothing, every symbol decodes to the spelling it was read
 *  from, and decoding then encoding gives the same bytes. Validity is separate: see validate(). */
export function isLossless(ipa) {
  try {
    const { bytes, issues } = encodeReport(ipa);
    if (issues.length) return false;
    for (const [, sym, b] of tokens(canonicalize(ipa))) if (TABLE.get(b).normalize("NFD") !== sym) return false;
    const again = encode(decode(bytes));
    return again.length === bytes.length && again.every((x, k) => x === bytes[k]);
  } catch (e) { return false; }
}

// ---- helpers ---------------------------------------------------------------------------------
export const toHex = seq => Array.from(seq, x => Number(x).toString(16).padStart(2, "0")).join("");
export function fromHex(hex) {
  const h = String(hex).replace(/\s+/g, "");
  if (h.length % 2 || /[^0-9a-f]/i.test(h)) throw new Error("fromHex: not a hex string");
  return Uint8Array.from(h.match(/../g) || [], x => parseInt(x, 16));
}
