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
    for (const path of this.#waiting.keys()) {
      let file = desk.find(path);
      if (!file && desk.files.length < MOST_TABS) { file = new OpenFile(path); desk.files = [...desk.files, file]; }
      if (file && file.phase !== 'open') file.waiting = true;
    }
    desk.active ??= desk.files[0] ?? null;
    if (this.#waiting.size) desk.changed();
  }

  /** The draft that waits for this file; it is his text from now on. */
  taken(file: OpenFile): Draft | null {
    const draft = file.root ? null : this.#waiting.get(file.path) ?? null;
    this.#waiting.delete(file.path);
    file.waiting = false;
    return draft;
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
    if (may !== 'kept') await this.#store.drop(file.path);
    else if (!await this.#store.put(file.path, { text, sha256: file.base, at: Math.floor(Date.now() / 1000) })) state = 'cannot';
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
    this.#waiting.delete(file.path);
    if (!file.root) void this.#store.drop(file.path);
  }

  /** "Clear drafts": of files that are open the next one comes with the next key. */
  async clear(): Promise<void> {
    this.#waiting.clear();
    for (const file of this.#desk.files) { file.waiting = false; if (file.draft === 'kept') file.draft = 'none'; }
    await this.#store.clear();
    this.#desk.changed();
  }

  stop(): void {
    clearTimeout(this.#timer);
    this.stopped = true;
    this.#noted.clear();
    this.#waiting.clear();
  }
}
