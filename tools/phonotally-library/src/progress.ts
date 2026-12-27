/** Turning saved transcriptions into a comparison over time. Pure functions: no DOM, no database. */

export interface ProcessCount {
  key: string;
  name: string;
  n: number;
  of: number;
}

export interface Score {
  pcc: number;
  correct: number;
  consonants: number;
  /** One entry per answered item: word + target, used to tell whether two samples used the same words. */
  items: string[];
  procs: ProcessCount[];
  /** Opportunities for every process, including those that never occurred. */
  opportunities: Record<string, number>;
}

export interface SessionInput {
  id: string;
  date: string;
  type: string;
  sample: string;
  rejected: string[];
}

export interface ScoredSession extends SessionInput {
  score: Score;
  /** Why this can't be compared directly with the session before it (empty when it can). */
  changes: string[];
}

export type Scorer = (sample: string, rejected: string[], onlyItems?: ReadonlySet<string>) => Score;

const sameSet = (a: ReadonlySet<string>, b: ReadonlySet<string>): boolean => a.size === b.size && [...a].every((x) => b.has(x));

/** `sessions` must be oldest first. */
export function scoreSessions(sessions: readonly SessionInput[], score: Scorer): ScoredSession[] {
  const out: ScoredSession[] = [];
  for (const s of sessions) {
    const scored = score(s.sample, s.rejected);
    const prev = out[out.length - 1];
    const changes: string[] = [];
    if (prev) {
      if (prev.type !== s.type) changes.push(`sample type changed from ${prev.type} to ${s.type}`);
      const a = new Set(prev.score.items);
      const b = new Set(scored.items);
      if (!sameSet(a, b)) changes.push(`different words (${[...b].filter((x) => a.has(x)).length} of ${b.size} were in the previous sample)`);
    }
    out.push({ ...s, score: scored, changes });
  }
  return out;
}

export interface SharedComparison {
  words: number;
  first: Score;
  last: Score;
}

/** First and latest sample scored only on the words both contain. Null when that says nothing useful. */
export function sharedComparison(all: readonly ScoredSession[], score: Scorer): SharedComparison | null {
  const first = all[0];
  const last = all[all.length - 1];
  if (!first || !last || first === last || first.type !== last.type) return null;
  const a = new Set(first.score.items);
  const shared = new Set(last.score.items.filter((x) => a.has(x)));
  if (!shared.size) return null;
  return { words: shared.size, first: score(first.sample, first.rejected, shared), last: score(last.sample, last.rejected, shared) };
}

export interface ProcessRow {
  key: string;
  name: string;
  /** One cell per session; null when the sample gave no chance to show the process. */
  cells: Array<{ n: number; of: number } | null>;
}

export function processRows(all: readonly ScoredSession[]): ProcessRow[] {
  const names = new Map<string, string>();
  for (const s of all) for (const p of s.score.procs) names.set(p.key, p.name);
  return [...names]
    .map(([key, name]) => ({
      key,
      name,
      cells: all.map((s) => {
        const hit = s.score.procs.find((p) => p.key === key);
        if (hit) return { n: hit.n, of: hit.of };
        const of = s.score.opportunities[key] ?? 0;
        return of ? { n: 0, of } : null;
      }),
    }))
    .sort((a, b) => Math.max(...b.cells.map((c) => c?.n ?? 0)) - Math.max(...a.cells.map((c) => c?.n ?? 0)));
}

/** Whole months between two ISO dates; null if either is missing or out of order. */
export function ageMonths(dob: string | null, at: string): number | null {
  if (!dob) return null;
  const [y1, m1, d1] = dob.slice(0, 10).split('-').map(Number) as [number, number, number];
  const [y2, m2, d2] = at.slice(0, 10).split('-').map(Number) as [number, number, number];
  const m = (y2 - y1) * 12 + (m2 - m1) - (d2 < d1 ? 1 : 0);
  return Number.isFinite(m) && m >= 0 ? m : null;
}
