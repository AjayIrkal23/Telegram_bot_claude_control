import type { Extension, Text } from '@codemirror/state';
import type { ViewUpdate } from '@codemirror/view';
import { holdPage, isPhone, VpcError } from '../../../core/index.ts';
import { goTo } from '../editor/commands.ts';
import { speaking, stepping } from '../editor/parts.ts';
import { newState } from '../editor/setup.ts';
import { DraftStore, type Drafts, type Draft } from '../lib/drafts.ts';
import { keep, MOST_TABS, readKept, withRecent, type Kept } from '../lib/kept.ts';
import { indentOf, languageOf, loadLanguage } from '../lib/languages.ts';
import { changesTo, take } from '../lib/shape.ts';
import type { Calls, Opened, Place, Project } from '../types/code.ts';
import { Bell } from './bell.ts';
import { DraftKeeper } from './drafting.ts';
import { keyOf, OpenFile, versionOf } from './file.ts';

export const asError = (error: unknown): VpcError => (error instanceof VpcError ? error : new VpcError('failed', error instanceof Error ? error.message : String(error)));
const apple = (): boolean => isPhone && !/Android/i.test(navigator.userAgent);
const nobody: Calls = { open: () => Promise.reject(new VpcError('offline', '')), save: () => Promise.reject(new VpcError('offline', '')) };

/**
 * Everything that is open of one PC. It lives beside the pages, because a text that he has not saved must outlive a look at another page; what must also outlive the
 * app itself lies in the drafts.
 */
export class Desk {
  readonly pc: string;
  readonly drafts: DraftKeeper;
  calls: Calls = nobody;
  kept: Kept;
  files: OpenFile[] = [];
  active: OpenFile | null = null;
  /** The one at the right, on a computer, and whether he works in that one. */
  second: OpenFile | null = null;
  inSecond = false;
  /** The find bar of each file that has one open. */
  finders = new Map<OpenFile, HTMLElement>();
  /** Tabs, dots, versions, everything but the cursor. */
  readonly bell = new Bell();
  /** The cursor alone: it moves with every key. */
  readonly moved = new Bell();
  /** What stands beside a text that is compared; the page sets it, because its buttons need words. */
  beside: (original: Text, file: OpenFile) => Extension = () => [];
  readonly ready: Promise<void>;
  #time = 0;
  #release: (() => void) | null = null;

  constructor(pc: string, drafts: Drafts = new DraftStore(pc)) {
    this.pc = pc;
    this.kept = readKept(pc);
    this.files = this.kept.files.map(({ path, line }) => Object.assign(new OpenFile(path), { place: { line } }));
    this.active = this.files.find(({ path }) => path === this.kept.active) ?? this.files[0] ?? null;
    this.drafts = new DraftKeeper(this, drafts);
    this.ready = this.drafts.find();
  }

  /** The one that Save, Find and the status line are about. */
  get current(): OpenFile | null { return this.inSecond && this.second ? this.second : this.active; }

  /** Something other than the cursor has changed. */
  changed(): void {
    const held = this.files.some((one) => one.phase === 'open' && (one.dirty || one.saving));       // a draft that waits is safe already
    if (held && !this.#release) this.#release = holdPage();
    else if (!held && this.#release) { this.#release(); this.#release = null; }
    this.bell.ring();
  }

  /** At once, not in two seconds: after a saving the old draft would else come back as if he had written it later. */
  keepDraft(file: OpenFile): void { this.drafts.note(file); this.drafts.now(); }

  set(patch: Partial<Kept>): void { this.kept = { ...this.kept, ...patch }; this.write(); this.bell.ring(); }

  /** On this device, but not in a browser that is his only for today. */
  write(): void {
    if (this.drafts.guest) return;
    const files = this.files.filter(({ root }) => !root)
      .map((file) => ({ path: file.path, line: file.phase === 'open' ? file.state.doc.lineAt(file.state.selection.main.head).number : file.place?.line ?? 1 }));
    keep(this.pc, { ...this.kept, files, active: this.active?.root ? null : this.active?.path ?? null });
  }

  find(path: string, root = false): OpenFile | undefined { const key = keyOf(path, root); return this.files.find((file) => file.key === key); }

  choose(project: Project): void { this.set({ project, recent: withRecent(this.kept.recent, project) }); }

  /** Puts it in front. Over when its text is there. */
  async show(file: OpenFile, place?: Place): Promise<void> {
    this.#time += 1;
    file.used = this.#time;
    this.inSecond = file === this.second;
    if (!this.inSecond) this.active = file;
    if (file.project && file.project.root !== this.kept.project?.root) this.choose(file.project);
    if (place) { if (file.view) goTo(file.view, place); else file.place = place; }
    this.write();
    this.changed();
    if (file.phase === 'waiting' || file.phase === 'failed') await this.read(file);
  }

  /** A path that he tapped somewhere. A folder becomes the project; what cannot be opened stands there as a tab that says why. */
  async arrive(path: string, { root = false, place, folder }: { root?: boolean; place?: Place; folder?: boolean } = {}): Promise<void> {
    const known = this.find(path, root);
    if (known) { await this.show(known, place); return; }
    if (folder === false) { const file = this.add(path, root); if (file) await this.show(file, place); return; }
    let opened: Opened | VpcError;
    try {
      const answer = await this.calls.open(path, root);
      if (answer.dir) { this.choose(answer.project); return; }
      opened = answer;
    } catch (failed) { opened = asError(failed); }
    if (opened instanceof VpcError && opened.code === 'locked') throw opened;
    const file = this.find(path, root) ?? this.add(path, root);
    if (!file) return;
    if (place) file.place = place;
    if (opened instanceof VpcError) this.failed(file, opened); else await this.take(file, opened);
    void this.show(file, file.view ? place : undefined);
  }

  /** The thirteenth takes the place of the one that he has not looked at for the longest time; null: all of them hold something unsaved. */
  add(path: string, root = false): OpenFile | null {
    if (this.files.length >= MOST_TABS) {
      const [oldest] = this.files.filter((file) => !file.dirty && !file.saving && file !== this.second).sort((a, b) => a.used - b.used);
      if (!oldest) { this.full = true; this.changed(); return null; }
      this.remove(oldest);
    }
    const file = new OpenFile(path, root);
    this.files = [...this.files, file];
    return file;
  }
  /** Twelve files with changes: the page says that one has to be saved first. */
  full = false;

  async read(file: OpenFile): Promise<void> {
    file.phase = 'reading';
    this.changed();
    try {
      const opened = await this.calls.open(file.path, file.root);
      if (opened.dir) throw new VpcError('refused', 'That is a folder now.');
      await this.take(file, opened);
    } catch (failed) { this.failed(file, asError(failed)); }
    this.changed();
  }

  /** The text is there. A draft of it lies over it, as his own change that Undo takes back. */
  async take(file: OpenFile, opened: Opened): Promise<void> {
    await this.ready;
    const now = versionOf(opened);
    file.project = opened.project;
    this.fill(file, now.doc, now.canWrite);
    file.shape = now.shape;
    file.since(now);
    file.phase = 'open';
    file.trouble = null;
    const draft = this.drafts.taken(file);
    if (draft) this.#over(file, draft);
    if (draft && file.dirty && draft.sha256 !== now.sha256) {
      file.base = draft.sha256;
      file.saved = null;
      file.trouble = { kind: 'changed', theirs: now, kept: false };
    }
    if (file === this.active && file.project) this.choose(file.project);
  }

  #over(file: OpenFile, draft: Draft): void {
    const { doc, shape } = take(draft.text);
    if (doc.eq(file.state.doc)) return;
    file.shape = shape;
    file.apply({ changes: changesTo(file.state.doc, doc) });
  }

  /** The file is gone, or not to be read any more. A text of his that waits here is not. */
  failed(file: OpenFile, error: VpcError): void {
    const gone = error.code === 'not_found';
    const draft = gone || error.code === 'refused' ? this.drafts.taken(file) : null;
    if (!draft) { file.phase = 'failed'; file.error = error; return; }
    const { doc, shape } = take(draft.text);
    this.fill(file, doc, true);
    Object.assign(file, { phase: 'open', shape, base: draft.sha256, saved: null, trouble: gone ? { kind: 'gone' } : { kind: 'unreadable', error } });
  }

  fill(file: OpenFile, doc: Text, canWrite: boolean): void {
    const name = file.path.slice(Math.max(file.path.lastIndexOf('/'), file.path.lastIndexOf('\\')) + 1);
    file.language = languageOf(name, doc.line(1).text);
    const host = {
      name: `${name} on ${this.pc}`, updated: (update: ViewUpdate) => this.updated(file, update),
      finder: (box: HTMLElement | null) => { if (box) this.finders.set(file, box); else this.finders.delete(file); queueMicrotask(() => this.bell.ring()); },
    };
    file.state = newState(doc, { canWrite, unit: indentOf(doc.iterLines(), file.language), host, device: { touch: isPhone, apple: apple() } });
    void this.speak(file, file.language);
  }

  async speak(file: OpenFile, language: string): Promise<void> {
    file.language = language;
    const support = await loadLanguage(language);
    if (file.language === language) file.apply({ effects: speaking(support) });
    this.bell.ring();
  }
  step(file: OpenFile, unit: string): void { file.apply({ effects: stepping(unit) }); this.bell.ring(); }

  updated(file: OpenFile, update: ViewUpdate): void {
    const before = file.dirty;
    file.state = update.state;
    if (update.docChanged) this.drafts.note(file);
    if (update.docChanged && before !== file.dirty) this.changed();
    if (update.docChanged || update.selectionSet) this.moved.ring();
  }

  remove(file: OpenFile): void {
    const at = this.files.indexOf(file);
    this.files = this.files.filter((one) => one !== file);
    if (this.second === file) { this.second = null; this.inSecond = false; }
    if (this.active === file) {
      const rest = this.files.filter((one) => one !== this.second);
      this.active = rest[Math.min(at, rest.length - 1)] ?? this.second;
      if (this.active === this.second) this.second = null;
    }
    this.drafts.drop(file);
    this.write();
    this.changed();
    if (this.active?.phase === 'waiting') void this.read(this.active);
  }

  /** The PC has taken this device off its list: nothing of its files stays here. */
  forget(): void {
    this.files = [];
    this.active = null;
    this.second = null;
    this.drafts.stop();
    this.changed();
  }
}

const desks = new Map<string, Desk>();
export function deskOf(pc: string): Desk {
  if (!desks.has(pc)) desks.set(pc, new Desk(pc));
  return desks.get(pc)!;
}
/** For tests: as after the app was closed. */
export const closeDesks = (): void => desks.clear();
