/**
 * Saved children, sessions, reports and progress for PhonoTally, on Icebolt.
 *
 * Everything lives in one SQLite file in a "PhonoTally" folder in the
 * clinician's own Google Drive (drive.file scope). This site never receives it.
 * Nothing here loads (no Google script, no database engine) until the clinician
 * opens the "Saved children" section.
 *
 * Two rules protect children's records:
 *  - words on screen can only be saved to the child they were opened from, and
 *  - the client's name is never written to the file.
 */
import { createIceboltApp, type IceboltApp } from 'nivlahkicebolt/app';
import type { SqlJsDatabaseLike } from 'nivlahkicebolt/runtime';
import { openIceboltClient, schemaMeta, type ChildrenRow, type SessionsRow } from './db/icebolt-client';
import { ageMonths, processRows, scoreSessions, sharedComparison, type ScoredSession, type Scorer } from './progress';

/** Everything on screen that belongs to one session. */
export interface Snapshot {
  name: string;
  dob: string;
  date: string;
  examiner: string;
  credentials: string;
  sampleType: string;
  norms: string;
  customNorms: unknown;
  referral: string;
  reviewed: boolean;
  sample: string;
  rejected: string[];
  /** Without the client's name. */
  reportHtml: string;
  reportEdited: boolean;
}

/** Exposed by PHONOTALLY/index.html. */
export interface PhonoTallyApi {
  readonly scorer: string;
  snapshot(): Snapshot;
  open(s: Snapshot, options: { keepReport: boolean }): void;
  score: Scorer;
  message(text: string): void;
  /** Set by this file: true when what is on screen is safely in Drive. */
  isSaved?: () => boolean;
}

declare global {
  interface Window {
    PHONOTALLY_API?: PhonoTallyApi;
    initSqlJs?: (config: { locateFile: (file: string) => string }) => Promise<{ Database: new (data?: Uint8Array) => SqlJsDatabaseLike }>;
  }
}

type Client = ReturnType<typeof openIceboltClient>;
const VENDOR = new URL('./vendor/', import.meta.url).href;
const SVG = 'http://www.w3.org/2000/svg';

function h<K extends keyof HTMLElementTagNameMap>(tag: K, props: Partial<HTMLElementTagNameMap[K]> = {}, ...kids: Array<Node | string>): HTMLElementTagNameMap[K] {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...kids);
  return el;
}
function s(tag: string, attrs: Record<string, string | number>, ...kids: Array<Node | string>): SVGElement {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  el.append(...kids);
  return el;
}

function loadSql(): Promise<{ Database: new (data?: Uint8Array) => SqlJsDatabaseLike }> {
  return new Promise<void>((resolve, reject) => {
    if (window.initSqlJs) return resolve();
    document.head.append(h('script', { src: `${VENDOR}sql-wasm.js`, async: true, onload: () => resolve(), onerror: () => reject(new Error('Could not load the database engine.')) }));
  }).then(() => window.initSqlJs!({ locateFile: (f) => `${VENDOR}${f}` }));
}

const day = (iso: string): string => new Date(`${iso.slice(0, 10)}T00:00`).toLocaleDateString([], { year: 'numeric', month: 'short', day: 'numeric' });
const age = (dob: string | null, at: string): string => {
  const m = ageMonths(dob, at);
  return m === null ? '' : `${Math.floor(m / 12)};${m % 12}`;
};

/** Words of a name worth looking for in free text ("Al" would match too much). */
export function nameInText(name: string, text: string): string | null {
  const words = text.toLowerCase().split(/[^\p{L}\p{N}]+/u);
  return name.split(/[^\p{L}\p{N}]+/u).find((w) => w.length >= 3 && words.includes(w.toLowerCase())) ?? null;
}

const textOf = (html: string): string => new DOMParser().parseFromString(html, 'text/html').body.textContent ?? '';

class Library {
  readonly #api: PhonoTallyApi;
  readonly #box: HTMLElement;
  readonly #body = h('div', { className: 'lib-body' });
  readonly #msg = h('p', { className: 'lib-msg' });
  #app: IceboltApp<Client>;
  #childId = '';
  #open: { id: string; childId: string } | null = null;
  #savedAs = '';

  constructor(api: PhonoTallyApi, box: HTMLElement, clientId: string) {
    this.#api = api;
    this.#box = box;
    this.#msg.setAttribute('role', 'status');
    const mount = h('div', { className: 'lib-mount' });
    box.replaceChildren(mount, this.#msg, this.#body);
    this.#app = createIceboltApp<Client>({
      appId: 'phonotally',
      appName: 'PhonoTally',
      clientId,
      open: openIceboltClient,
      schemaMeta,
      sqlite: loadSql,
      requireEncryption: true, // client data never sits in Drive readable
      mount,
      onReady: (client) => {
        this.#detach();
        this.#childId = '';
        client.onChange(() => this.#render());
        this.#render();
      },
      notify: (m) => this.#say(m),
    });
    this.#app.ready.catch((e: unknown) => this.#say(e instanceof Error ? e.message : String(e)));
    // The controls are redrawn once connecting or disconnecting has finished.
    new MutationObserver(() => this.#render()).observe(mount, { childList: true, subtree: true });

    api.isSaved = () => this.#open !== null && this.#app.connected && !this.#app.client?.isDirty && this.#fingerprint() === this.#savedAs;
    // Clear and the example cases put a different child on screen.
    window.addEventListener('phonotally:reset', () => {
      this.#detach();
      this.#childId = '';
      this.#render();
    });
    window.addEventListener('beforeunload', (e) => {
      if (this.#app.connected && this.#app.client?.isDirty) e.preventDefault();
    });
  }

  #say(text: string): void {
    this.#msg.textContent = text;
  }

  #detach(): void {
    this.#open = null;
    this.#savedAs = '';
  }

  #fingerprint(): string {
    const { reportHtml, name: _name, ...rest } = this.#api.snapshot();
    return JSON.stringify([rest, rest.reportEdited ? reportHtml : '']);
  }

  #unsaved(): boolean {
    return this.#api.snapshot().sample.trim() !== '' && this.#fingerprint() !== this.#savedAs;
  }

  // ---------------------------------------------------------------- children

  #addChild(): void {
    const db = this.#app.client!;
    const snap = this.#api.snapshot();
    const code = h('input', { type: 'text', maxLength: 40, autocomplete: 'off', placeholder: 'e.g. KT-01' });
    const dob = h('input', { type: 'date', value: this.#open ? '' : snap.dob });
    const err = h('p', { className: 'lib-err' });
    err.setAttribute('role', 'alert');
    const form = h(
      'form',
      { className: 'lib-form' },
      h('label', {}, 'Initials or code (not a name)', code),
      h('label', {}, 'Date of birth', dob),
      h('button', { type: 'submit', className: 'primary', textContent: 'Add child' }),
      h('button', { type: 'button', textContent: 'Cancel', onclick: () => this.#render() }),
      err,
    );
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const c = code.value.trim();
      if (!c) return void (err.textContent = 'Enter initials or a code.');
      if (db.table('children').select().some((x) => x.code.toLowerCase() === c.toLowerCase())) return void (err.textContent = `${c} is already in your list. Add a number to tell them apart.`);
      this.#childId = db.table('children').insert({ code: c, dob: dob.value || null }).id;
      this.#render();
    });
    this.#body.replaceChildren(form);
    code.focus();
  }

  #deleteChild(child: ChildrenRow, count: number): void {
    if (!window.confirm(`Delete ${child.code} and ${count} saved session${count === 1 ? '' : 's'}? This cannot be undone here. Google Drive keeps earlier versions of the file for a while.`)) return;
    const db = this.#app.client!;
    if (this.#open?.childId === child.id) this.#detach();
    this.#childId = '';
    db.transaction(() => {
      db.table('sessions').where({ child_id: child.id }).delete();
      db.table('children').where({ id: child.id }).delete();
    });
  }

  // ---------------------------------------------------------------- sessions

  #save(child: ChildrenRow, asNew = false): void {
    const db = this.#app.client!;
    const snap = this.#api.snapshot();
    const score = this.#api.score(snap.sample, snap.rejected);
    if (!score.items.length) return this.#say('There are no words to save yet.');
    if (this.#open && this.#open.childId !== child.id) return; // the button is not offered; never cross records
    if (child.dob && snap.dob && child.dob.slice(0, 10) !== snap.dob) {
      return this.#say(`Not saved. The date of birth on screen (${day(snap.dob)}) is not ${child.code}'s (${day(child.dob)}). Check that this is the right child.`);
    }
    const found = nameInText(snap.name, `${snap.referral} ${textOf(snap.reportHtml)}`);
    if (found && !window.confirm(`“${found}” from the client's name appears in the referral or report text, and would be saved to your Drive. Save anyway?`)) return this.#say('Not saved.');

    const fields = {
      eval_date: snap.date,
      sample: snap.sample,
      sample_type: snap.sampleType,
      rejected: snap.rejected as SessionsRow['rejected'],
      examiner: snap.examiner,
      credentials: snap.credentials,
      referral: snap.referral,
      norms: snap.norms,
      custom_norms: (snap.norms === 'custom' ? snap.customNorms : null) as SessionsRow['custom_norms'],
      reviewed: snap.reviewed,
      report_html: snap.reportHtml,
      report_edited: snap.reportEdited,
      scorer: this.#api.scorer,
      saved_pcc: score.pcc,
    };
    const current = asNew ? null : this.#open;
    const id = db.transaction(() => {
      if (!child.dob && snap.dob) db.table('children').where({ id: child.id }).update({ dob: snap.dob });
      if (current) {
        db.table('sessions').where({ id: current.id }).update({ ...fields, updated_at: new Date() });
        return current.id;
      }
      return db.table('sessions').insert({ child_id: child.id, ...fields }).id;
    });
    this.#open = { id, childId: child.id };
    this.#savedAs = this.#fingerprint();
    this.#say(`Saved to ${child.code}, ${day(snap.date)}.`);
    this.#render();
  }

  #openSession(child: ChildrenRow, row: SessionsRow): void {
    if (this.#unsaved() && !this.#isExample() && !window.confirm('What is on screen has not been saved. Open this session and lose it?')) return;
    // A report is kept as it was written if it was edited, or if scoring has changed since.
    const keepReport = row.report_edited || row.scorer !== this.#api.scorer;
    this.#api.open(
      {
        name: '',
        dob: child.dob?.slice(0, 10) ?? '',
        date: row.eval_date.slice(0, 10),
        examiner: row.examiner,
        credentials: row.credentials,
        sampleType: row.sample_type,
        norms: row.norms,
        customNorms: row.custom_norms,
        referral: row.referral,
        reviewed: row.reviewed,
        sample: row.sample,
        rejected: Array.isArray(row.rejected) ? row.rejected.filter((x): x is string => typeof x === 'string') : [],
        reportHtml: row.report_html,
        reportEdited: row.report_edited,
      },
      { keepReport },
    );
    this.#open = { id: row.id, childId: child.id };
    this.#savedAs = this.#fingerprint();
    this.#say(`Opened ${child.code}, ${day(row.eval_date)}. Names aren't saved, so type the client's name again if the report needs it.`);
    this.#render();
  }

  #isExample(): boolean {
    return this.#box.dataset['example'] === 'true';
  }

  #deleteSession(child: ChildrenRow, row: SessionsRow): void {
    if (!window.confirm(`Delete ${child.code}'s session from ${day(row.eval_date)}? This cannot be undone here.`)) return;
    if (this.#open?.id === row.id) this.#detach();
    this.#app.client!.table('sessions').where({ id: row.id }).delete();
  }

  // ---------------------------------------------------------------- render

  #render(): void {
    const db = this.#app.client;
    if (!db || !this.#app.connected) {
      this.#body.replaceChildren(
        h('p', { textContent: 'Keep samples and reports for each child, and see how scores change between sessions. They are encrypted with your passphrase and saved in a PhonoTally folder in your own Google Drive; this site never receives them.' }),
        h('p', { className: 'desc', textContent: 'If HIPAA applies to you, use a Google Workspace account covered by a signed agreement with Google (a BAA), not a personal Gmail account. In a school, ask your district first.' }),
      );
      return;
    }
    const children = db.table('children').orderBy('code', 'asc').select();
    if (!children.some((c) => c.id === this.#childId)) this.#childId = '';
    const pick = h('select', { onchange: () => { this.#childId = pick.value; this.#say(''); this.#render(); } }, h('option', { value: '', textContent: children.length ? 'Choose a child…' : 'No children yet' }));
    pick.setAttribute('aria-label', 'Child');
    for (const c of children) pick.append(h('option', { value: c.id, textContent: c.code }));
    pick.value = this.#childId;
    const bar = h('div', { className: 'lib-row' }, pick, h('button', { type: 'button', textContent: 'New child', onclick: () => this.#addChild() }));
    const child = children.find((c) => c.id === this.#childId);
    if (!child) return this.#body.replaceChildren(bar, h('p', { className: 'desc', textContent: 'Choose or add a child to save what is on screen.' }));

    const rows = db.table('sessions').where({ child_id: child.id }).select()
      .sort((a, b) => a.eval_date.localeCompare(b.eval_date) || a.created_at.localeCompare(b.created_at));
    const onScreen = this.#open && children.find((c) => c.id === this.#open!.childId);
    if (onScreen && onScreen.id !== child.id) {
      bar.append(h('span', { className: 'warn', textContent: `The words on screen belong to ${onScreen.code}. Press Clear before starting a session for ${child.code}.` }));
    } else if (this.#open) {
      bar.append(
        h('button', { type: 'button', className: 'primary', textContent: 'Save changes', onclick: () => this.#save(child) }),
        h('button', { type: 'button', textContent: 'Save as a new session', onclick: () => this.#save(child, true) }),
      );
    } else {
      bar.append(h('button', { type: 'button', className: 'primary', textContent: `Save session to ${child.code}`, onclick: () => this.#save(child) }));
    }

    const scored = scoreSessions(
      rows.map((r) => ({ id: r.id, date: r.eval_date.slice(0, 10), type: r.sample_type, sample: r.sample, rejected: Array.isArray(r.rejected) ? (r.rejected as unknown[]).filter((x): x is string => typeof x === 'string') : [] })),
      this.#api.score,
    );
    const list = h('ul', { className: 'lib-list' });
    [...rows].reverse().forEach((r) => {
      const now = scored.find((x) => x.id === r.id)!.score;
      const moved = r.scorer !== this.#api.scorer && r.saved_pcc !== null && Math.abs(r.saved_pcc - now.pcc) >= 0.05;
      const a = age(child.dob, r.eval_date);
      list.append(
        h('li', { className: this.#open?.id === r.id ? 'on' : '' },
          h('button', { type: 'button', className: 'lib-open', onclick: () => this.#openSession(child, r) },
            h('b', { textContent: day(r.eval_date) }),
            h('span', { textContent: [a && `age ${a}`, `${now.pcc.toFixed(1)}% consonants correct`, `${now.items.length} words`, r.reviewed ? 'reviewed' : 'draft'].filter(Boolean).join(' · ') }),
            ...(moved ? [h('span', { textContent: `Scored ${r.saved_pcc!.toFixed(1)}% when saved; the scoring rules have changed since.` })] : [])),
          h('button', { type: 'button', textContent: 'Delete', ariaLabel: `Delete session from ${day(r.eval_date)}`, onclick: () => this.#deleteSession(child, r) })),
      );
    });
    this.#body.replaceChildren(
      bar,
      ...(rows.length ? [list] : [h('p', { className: 'desc', textContent: `No sessions saved for ${child.code} yet.` })]),
      ...(scored.length > 1 ? [this.#progress(child, scored)] : rows.length ? [h('p', { className: 'desc', textContent: 'Progress appears here after a second session.' })] : []),
      h('button', { type: 'button', className: 'lib-del', textContent: `Delete ${child.code}`, onclick: () => this.#deleteChild(child, rows.length) }),
    );
  }

  #progress(child: ChildrenRow, all: ScoredSession[]): HTMLElement {
    const out = h('section', { className: 'lib-progress' }, h('h3', { textContent: 'Progress' }));
    const shared = sharedComparison(all, this.#api.score);
    if (shared) {
      out.append(h('p', { textContent: `On the ${shared.words} word${shared.words === 1 ? '' : 's'} in both the first and latest samples, consonants correct went from ${shared.first.correct} of ${shared.first.consonants} (${shared.first.pcc.toFixed(1)}%) to ${shared.last.correct} of ${shared.last.consonants} (${shared.last.pcc.toFixed(1)}%).` }));
    } else if (all[0]!.type !== all[all.length - 1]!.type) {
      out.append(h('p', { textContent: 'The first and latest samples are different types, so their scores are not directly comparable.' }));
    } else {
      out.append(h('p', { textContent: 'The first and latest samples have no words in common, so their scores are not directly comparable.' }));
    }
    out.append(this.#chart(all));
    const changed = all.filter((x) => x.changes.length);
    if (changed.length) {
      out.append(h('div', { className: 'match warn' }, 'The line breaks where samples are not directly comparable:', h('ul', {}, ...changed.map((x) => h('li', { textContent: `${day(x.date)}: ${x.changes.join('; ')}` })))));
    }
    const head = h('tr', {}, h('th', { textContent: 'Process' }), ...all.map((x) => h('th', { textContent: `${day(x.date)}${child.dob ? ` (${age(child.dob, x.date)})` : ''}` })));
    const body = processRows(all).map((r) => h('tr', {}, h('td', { textContent: r.name }), ...r.cells.map((c) => h('td', { className: 'num', textContent: c ? `${c.n} of ${c.of}` : 'not tested' }))));
    out.append(
      h('div', { className: 'lib-scroll' }, h('table', {}, h('thead', {}, head), h('tbody', {}, ...body))),
      h('p', { className: 'desc', textContent: 'Every session is rescored from its transcription with today’s rules. A change of one or two words can be chance; this is not a test of significance.' }),
    );
    return out;
  }

  #chart(all: ScoredSession[]): SVGElement {
    const W = 560, H = 190, L = 40, R = 30, T = 22, B = 28;
    const times = all.map((x) => Date.parse(x.date));
    const t0 = times[0]!, span = times[times.length - 1]! - t0;
    const x = (i: number): number => L + 28 + (W - L - R - 28) * (span ? (times[i]! - t0) / span : i / (all.length - 1));
    const y = (v: number): number => T + (H - T - B) * (1 - v / 100);
    const g = s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'lib-chart', role: 'img', 'aria-label': `Percent consonants correct: ${all.map((p) => `${day(p.date)} ${p.score.pcc.toFixed(1)}%`).join(', ')}` });
    for (const v of [0, 50, 100]) g.append(s('line', { x1: L, x2: W - R, y1: y(v), y2: y(v), class: 'grid' }), s('text', { x: L - 6, y: y(v) + 4, 'text-anchor': 'end' }, `${v}%`));
    all.forEach((p, i) => {
      if (i && !p.changes.length) g.append(s('line', { x1: x(i - 1), y1: y(all[i - 1]!.score.pcc), x2: x(i), y2: y(p.score.pcc), class: 'line' }));
    });
    let lastLabel = -1e9;
    all.forEach((p, i) => {
      g.append(s('circle', { cx: x(i), cy: y(p.score.pcc), r: 4.5, class: 'dot' }, s('title', {}, `${day(p.date)}: ${p.score.pcc.toFixed(1)}%`)));
      if (x(i) - lastLabel < 74 && i !== 0) return;
      lastLabel = x(i);
      g.append(s('text', { x: x(i), y: y(p.score.pcc) - 10, 'text-anchor': 'middle', class: 'val' }, `${p.score.pcc.toFixed(0)}%`), s('text', { x: x(i), y: H - 8, 'text-anchor': i === 0 ? 'start' : i === all.length - 1 ? 'end' : 'middle' }, day(p.date)));
    });
    return g;
  }
}

function mount(): void {
  const section = document.getElementById('library') as HTMLDetailsElement | null;
  const box = document.getElementById('libraryBox');
  const api = window.PHONOTALLY_API;
  const clientId = box?.dataset['googleClientId']?.trim() ?? '';
  if (!section || !box || !api || !clientId) return; // not switched on yet: the section stays hidden
  section.hidden = false;
  let started = false;
  const start = (): void => {
    if (started || !section.open) return;
    started = true;
    new Library(api, box, clientId);
  };
  section.addEventListener('toggle', start);
  start();
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount, { once: true });
else mount();
