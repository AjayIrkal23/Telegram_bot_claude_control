import { VpcError } from '../../../core/net/error.ts';
import type { Draft, Drafts } from '../lib/drafts.ts';
import { sha256 } from '../lib/shape.ts';
import type { Calls, Opened, Project, Saved } from '../types/code.ts';

export const PROJECT: Project = { root: '/home/mercy/CODE_FILES/face_detect', name: 'face_detect', git: true };
export const AT = `${PROJECT.root}/src/app.ts`;
type Kept = { text: string; mtime: number; secret?: boolean; readOnly?: boolean };

/** A disk that compares, refuses and keeps like code.open and code.save of the PC. `write` is somebody else: Claude. */
export class FakeDisk implements Calls {
  files = new Map<string, Kept>();
  folders = new Set([PROJECT.root, `${PROJECT.root}/src`, `${PROJECT.root}/tests`]);
  project: Project = PROJECT;
  /** Every saving that the page has sent, with the version that it went over. */
  asked: { path: string; text: string; sha256: string }[] = [];
  /** What happens in the moment before the next saving takes its place, or after it. */
  before: (() => void) | null = null;
  answerLost = false;
  away = false;
  refuse: VpcError | null = null;
  /** The next text that is read reaches the page only after this. */
  slow: Promise<unknown> | null = null;
  #now = 1_766_480_000;

  constructor(files: Record<string, string> = {}) { for (const [path, text] of Object.entries(files)) this.write(path, text); }

  write(path: string, text: string, more: Partial<Kept> = {}): void { this.#now += 60; this.files.set(path, { ...this.files.get(path), text, mtime: this.#now, ...more }); }
  text(path = AT): string | undefined { return this.files.get(path)?.text; }

  async open(path: string): Promise<any> {
    if (this.away) throw new VpcError('offline', 'mercy is not connected.');
    if (this.refuse) throw this.refuse;
    if (this.folders.has(path)) return { path, dir: true, project: this.project };
    const file = this.files.get(path);
    if (!file) throw new VpcError('not_found', 'It is not there any more.', { reason: 'gone' });
    const size = new TextEncoder().encode(file.text).length;
    if (size > 2 * 1024 * 1024) throw new VpcError('refused', 'The editor takes up to 2 MB.', { reason: 'large', size });
    const found: Opened = {
      path, text: file.text, size, mtime: file.mtime, sha256: await sha256(file.text), can_write: !file.readOnly, secret: file.secret ?? false, project: this.project,
    };
    const { slow } = this;
    this.slow = null;
    await slow;
    return found;
  }

  async save(path: string, text: string, over: string): Promise<Saved> {
    if (this.away) throw new VpcError('offline', 'mercy is not connected.');
    if (this.refuse) throw this.refuse;
    this.asked.push({ path, text, sha256: over });
    this.before?.();
    this.before = null;
    const file = this.files.get(path);
    if (!over && file) throw new VpcError('busy', 'There is something of that name already.');
    if (over && !file) throw new VpcError('not_found', 'It is not there any more.');
    if (over && file && await sha256(file.text) !== over) throw new VpcError('busy', 'It changed on the PC since you opened it.');
    this.write(path, text);
    if (this.answerLost) { this.answerLost = false; throw new VpcError('offline', 'mercy does not answer.'); }
    return { sha256: await sha256(text), secret: this.files.get(path)!.secret ?? false, mtime: this.files.get(path)!.mtime, size: text.length };
  }

  /** The rows of the topic `code_files`. */
  async rows(paths: string[]): Promise<{ path: string; sha256?: string; gone?: true }[]> {
    return Promise.all(paths.map(async (path) => (this.files.has(path) ? { path, sha256: await sha256(this.files.get(path)!.text), size: 1, mtime: 1 } : { path, gone: true as const })));
  }
}

/** In place of IndexedDB, which jsdom does not have. The real one is tried in check.mjs. */
export class FakeDrafts implements Drafts {
  kept: Map<string, Draft>;
  broken = false;
  constructor(kept: Record<string, Draft> = {}) { this.kept = new Map(Object.entries(kept)); }
  all = async () => new Map(this.kept);
  put = async (path: string, draft: Draft) => { if (!this.broken) this.kept.set(path, draft); return !this.broken; };
  drop = async (path: string, text: string) => { if (this.kept.get(path)?.text === text) this.kept.delete(path); };
  clear = async () => { this.kept.clear(); };
}
