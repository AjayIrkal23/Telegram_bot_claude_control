import { MOST_TABS } from '../lib/kept.ts';
import type { Draft, Drafts } from '../lib/drafts.ts';
import { holdsSecret } from '../lib/secrets.ts';
import type { Desk } from './desk.ts';
import { OpenFile, type DraftState } from './file.ts';

const EVERY_MS = 2000;

/** Keeps what he has not saved on this device, every two seconds and at once when the app goes out of sight (ui-code.md 6). */
export class DraftKeeper {
  /** This browser is his only for today: nothing stays in it. */
  guest = false;
  /** The device was taken off the list of the PC: nothing is kept any more. */
  stopped = false;
  #desk: Desk;
  #store: Drafts;
  #waiting = new Map<string, Draft>();
  #noted = new Set<OpenFile>();
  /** The draft of each path as this window last read it from the store or wrote it there. */
  #mine = new Map<string, Draft>();
  #timer = 0;

  constructor(desk: Desk, store: Drafts) {
    this.#desk = desk;
    this.#store = store;
    const leaves = () => { this.now(); desk.write(); };
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') leaves(); });
    window.addEventListener('pagehide', leaves);
  }

  /** What an earlier opening has left. Each has its tab and its dot again, also when the list of tabs was lost. */
  async find(): Promise<void> {
    this.#waiting = await this.#store.all();
    const desk = this.#desk;
    for (const [path, draft] of this.#waiting) {
      this.#mine.set(path, draft);
      let file = desk.find(path);
      if (!file && desk.files.length < MOST_TABS) { file = new OpenFile(path); desk.files = [...desk.files, file]; }
      if (file && file.phase !== 'open') file.waiting = true;
    }
    desk.active ??= desk.files[0] ?? null;
    if (this.#waiting.size) desk.changed();
  }

  /** The draft that waits for this file; it is his text from now on. */
  taken(file: OpenFile): Draft | null {
    file.waiting = false;
    if (file.root) return null;                    // the draft of that path is of his own tab
    const draft = this.#waiting.get(file.path) ?? null;
    this.#waiting.delete(file.path);
    return draft;
  }

  /** The file has another name now, and its draft goes along: also one that still waits for the file to be opened. */
  move(file: OpenFile, to: string): void {
    const from = file.path;
    const copy = this.#waiting.get(from);
    if (!copy) { this.drop(file); file.moveTo(to); this.#desk.keepDraft(file); return; }
    this.#noted.delete(file);
    this.#waiting.delete(from);
    this.#mine.delete(from);
    file.moveTo(to);
    this.#waiting.set(to, copy);
    this.#mine.set(to, copy);                     // what this window shows, should the file be read before the store has answered
    void this.#carry(from, to, copy);
  }

  /** It goes as the store holds it now, not as this window read it at its start: a second window may have written since. */
  async #carry(from: string, to: string, copy: Draft): Promise<void> {
    const there = (await this.#store.all()).get(from);
    if (!there) return;
    if (!this.guest && !this.stopped && !await this.#store.put(to, there)) return;     // the old one stays
    if (this.#waiting.get(to) === copy) { this.#waiting.set(to, there); this.#mine.set(to, there); }
    await this.#store.drop(from, there.text);
  }

  /** Something of this file has changed: its draft follows soon. */
  note(file: OpenFile): void {
    if (this.stopped || file.phase !== 'open') return;
    this.#noted.add(file);
    this.#timer ||= window.setTimeout(() => this.now(), EVERY_MS);
  }

  now(): void {
    clearTimeout(this.#timer);
    this.#timer = 0;
    const noted = [...this.#noted];
    this.#noted.clear();
    for (const file of noted) void this.#keep(file);
  }

  async #keep(file: OpenFile): Promise<void> {
    if (!this.#desk.files.includes(file)) return;
    const { text } = file;
    const may = this.may(file, text);
    let state: DraftState = may;
    const last = this.#mine.get(file.path);
    if (may !== 'kept') await this.#forget(file.path);
    // Nothing new since this window last saw it: to write it again would lie over what a second window has written since.
    else if (last?.text !== text || last.sha256 !== file.base) {
      if (!await this.#put(file.path, { text, sha256: file.base, at: Math.floor(Date.now() / 1000) })) state = 'cannot';
    }
    if (state !== file.draft) { file.draft = state; this.#desk.bell.ring(); }
  }

  /** Whether his text may lie on this device; the same rule says whether it may stay on the screen after a lock. */
  may(file: OpenFile, text = file.text): DraftState {
    if (file.root) return 'root';
    if (!file.dirty) return 'none';
    if (this.guest) return 'today';
    return file.secret || holdsSecret(text) ? 'secret' : 'kept';
  }

  drop(file: OpenFile): void {
    this.#noted.delete(file);
    if (file.root) return;
    this.#waiting.delete(file.path);
    void this.#forget(file.path);
  }

  /** Noted before it is written, so that a saving right behind finds it. */
  async #put(path: string, draft: Draft): Promise<boolean> {
    const before = this.#mine.get(path);
    this.#mine.set(path, draft);
    if (await this.#store.put(path, draft)) return true;
    // Not taken: the store holds the older one still, and the next try writes again.
    if (this.#mine.get(path) === draft) { if (before) this.#mine.set(path, before); else this.#mine.delete(path); }
    return false;
  }

  /** A draft goes only while the store still holds the text that this window last saw: a second window may keep a newer one of the same file. */
  async #forget(path: string): Promise<void> {
    const last = this.#mine.get(path);
    if (!last) return;
    this.#mine.delete(path);
    await this.#store.drop(path, last.text);      // what this window writes from now on waits for this step in the store
  }

  /**
   * "Clear drafts": of files that are open the next one comes with the next key. A tab whose text is only a draft yet is read first, so that it stays open with it;
   * false: one could not be read, and nothing was cleared.
   */
  async clear(): Promise<boolean> {
    const { files } = this.#desk;
    await Promise.all(files.filter(({ waiting }) => waiting).map((file) => this.#desk.read(file)));
    if (files.some(({ waiting }) => waiting)) return false;
    this.#waiting.clear();
    this.#noted.clear();
    this.#mine.clear();                         // what a second window writes from now on is not this one's
    for (const file of files) if (file.draft === 'kept') file.draft = 'none';
    await this.#store.clear();
    this.#desk.changed();
    return true;
  }

  stop(): void {
    clearTimeout(this.#timer);
    this.stopped = true;
    this.#noted.clear();
    this.#waiting.clear();
  }
}
