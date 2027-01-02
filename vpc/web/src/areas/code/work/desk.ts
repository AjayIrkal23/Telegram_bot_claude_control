import type { Extension, Text } from '@codemirror/state';
import type { ViewUpdate } from '@codemirror/view';
import { holdPage, VpcError } from '../../../core/index.ts';
import { goTo } from '../editor/commands.ts';
import { stepping } from '../editor/parts.ts';
import { DraftStore, type Drafts } from '../lib/drafts.ts';
import { dropKept, keep, readKept, withRecent, type Kept } from '../lib/kept.ts';
import type { Calls, Place, Project } from '../types/code.ts';
import type { Naming } from '../types/naming.ts';
import { Bell } from './bell.ts';
import { DraftKeeper } from './drafting.ts';
import { keyOf, OpenFile } from './file.ts';
import * as opening from './opening.ts';
import * as tabs from './tabs.ts';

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
  /** A path is on its way, and nobody knows yet whether it is a file or a folder. */
  arriving = false;
  /** The sheet that asks for a name, with what he has typed: a lock takes the page away, and this outlives it. */
  naming: Naming | null = null;
  /** The find bar of each file that has one open. */
  finders = new Map<OpenFile, HTMLElement>();
  /** Tabs, dots, versions, everything but the cursor. */
  readonly bell = new Bell();
  /** The cursor alone: it moves with every key. */
  readonly moved = new Bell();
  /** He has made, renamed or moved a file himself: the tree looks again. */
  readonly stir = new Bell();
  /** What stands beside a text that is compared, and what says that no tab is free. The page sets both, because they need words. */
  beside: (original: Text, file: OpenFile) => Extension = () => [];
  onFull: () => void = () => {};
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
    if (this.drafts.guest || this.drafts.stopped) return;
    const files = this.files.filter(({ root }) => !root)
      .map((file) => ({ path: file.path, line: file.phase === 'open' ? file.state.doc.lineAt(file.state.selection.main.head).number : file.place?.line ?? 1 }));
    keep(this.pc, { ...this.kept, files, active: this.active?.root ? null : this.active?.path ?? null });
  }

  find(path: string, root = false): OpenFile | undefined { const key = keyOf(path, root); return this.files.find((file) => file.key === key); }

  choose(project: Project): void {
    const { project: now } = this.kept;
    if (now?.root !== project.root || now.git !== project.git) this.set({ project, recent: withRecent(this.kept.recent, project) });
  }

  /** Puts it in front. Over when its text is there. */
  async show(file: OpenFile, place?: Place): Promise<void> {
    this.#time += 1;
    file.used = this.#time;
    this.inSecond = file === this.second;
    if (!this.inSecond) this.active = file;
    if (file.project) this.choose(file.project);
    if (place) { if (file.view) goTo(file.view, place); else file.place = place; }
    this.write();
    this.changed();
    if (file.phase === 'waiting') await this.read(file);
  }

  arrive = (path: string, how?: Parameters<typeof opening.arrive>[2]): Promise<void> => opening.arrive(this, path, how);
  read = (file: OpenFile): Promise<void> => opening.read(this, file);
  speak = (file: OpenFile, language: string): Promise<void> => opening.speak(this, file, language);
  leads = (path: string): Promise<'folder' | 'file'> => opening.leads(this, path);
  step(file: OpenFile, unit: string): void { file.apply({ effects: stepping(unit) }); this.bell.ring(); }

  remove = (file: OpenFile): void => tabs.remove(this, file);
  openBeside = (path: string): void => tabs.beside(this, path);
  endBeside = (): void => tabs.endBeside(this);
  renamed = (from: string, to: string): void => tabs.renamed(this, from, to);
  holds = (from: string, to: string): OpenFile | undefined => tabs.inTheWay(this, from, to);

  /** The cursor went into this one of the two. */
  enter(file: OpenFile): void {
    const second = file === this.second;
    if (second !== this.inSecond) { this.inSecond = second; this.bell.ring(); }
  }

  /** The editor tells every key, and every change that came from the PC. */
  updated(file: OpenFile, update: ViewUpdate): void {
    const before = file.dirty;
    file.state = update.state;
    if (update.docChanged) this.drafts.note(file);
    if (update.docChanged && before !== file.dirty) this.changed();
    if (update.docChanged || update.selectionSet) this.moved.ring();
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
/** Only if something was open here already: before the unlock nobody makes one. */
export const openDesk = (pc: string): Desk | undefined => desks.get(pc);
export function forgetDesk(pc: string): void { desks.get(pc)?.forget(); desks.delete(pc); dropKept(pc); }
/** For tests: as after the app was closed. */
export const closeDesks = (make: (pc: string) => Desk = (pc) => new Desk(pc), pcs: string[] = []): void => { desks.forEach((desk) => desk.forget()); desks.clear(); pcs.forEach((pc) => desks.set(pc, make(pc))); };
