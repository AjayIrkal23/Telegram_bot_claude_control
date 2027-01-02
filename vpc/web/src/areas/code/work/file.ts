import { EditorState, type StateEffect, type Text, type TransactionSpec } from '@codemirror/state';
import type { EditorView } from '@codemirror/view';
import type { VpcError } from '../../../core/index.ts';
import { give, take, type Shape } from '../lib/shape.ts';
import type { Opened, Place, Project } from '../types/code.ts';

/** The file as it stood on the PC at one moment. */
export type Version = { doc: Text; shape: Shape; sha256: string; mtime: number; secret: boolean; canWrite: boolean };
export const versionOf = ({ text, sha256, mtime, secret, can_write }: Opened): Version => ({ ...take(text), sha256, mtime, secret, canWrite: can_write });

/** What stands between his text and the file on the PC. */
export type Trouble =
  /** Somebody else wrote it, and he has changes of his own. `kept`: he said "Keep mine", so the line is gone, but saving shows both first. */
  | { kind: 'changed'; theirs: Version; kept: boolean }
  | { kind: 'gone' }
  /** It cannot be read any more: too large by now, no text, no right. */
  | { kind: 'unreadable'; error: VpcError };

/** `none`: nothing to keep. `secret`, `root`, `today`: not allowed. `cannot`: this browser does not take it. */
export type DraftState = 'none' | 'kept' | 'secret' | 'root' | 'today' | 'cannot';

export const keyOf = (path: string, root: boolean): string => (root ? `root:${path}` : path);

/** One tab. Its text belongs to an `EditorState`, which lives on when no editor shows it. */
export class OpenFile {
  path: string;
  readonly root: boolean;
  key: string;
  phase: 'waiting' | 'reading' | 'open' | 'failed' = 'waiting';
  error: VpcError | null = null;
  project: Project | null = null;

  state: EditorState = EditorState.create();
  view: EditorView | null = null;
  scroll: StateEffect<unknown> | undefined;
  /** Where he wants to go as soon as the text is there. */
  place: Place | null = null;
  language = '';

  /** The version that his text began from, or that he has seen beside it: saving goes over this one and no other. */
  base = '';
  /** Its text; null: nobody has it any more, as after a draft of an older version. */
  saved: Text | null = null;
  shape: Shape = { eol: '\n', bom: false };
  mtime = 0;
  secret = false;
  canWrite = true;

  trouble: Trouble | null = null;
  /** The PC's version that stands beside his text now. */
  comparing: Version | null = null;
  saving = false;
  saveAgain = false;
  /** What was sent and not answered: a line that broke may have brought it there all the same. */
  sent: { sha256: string; doc: Text }[] = [];
  /** The reading that is on its way, and whether somebody has asked since it began. */
  looking: Promise<void> | null = null;
  lookAgain = false;
  /** Why it could not be saved. */
  wrong = '';
  draft: DraftState = 'none';
  /** A draft waits for this file: the dot stands there before the text is read. */
  waiting = false;
  used = 0;

  constructor(path: string, root = false) {
    this.path = path;
    this.root = root;
    this.key = keyOf(path, root);
    if (root) this.draft = 'root';
  }

  get dirty(): boolean {
    return this.phase === 'open' ? this.saved === null || !this.state.doc.eq(this.saved) : this.waiting;
  }

  get text(): string { return give(this.state.doc, this.shape); }

  moveTo(path: string): void { this.path = path; this.key = keyOf(path, this.root); }

  /** The version that the next saving goes over is now this one. */
  since(version: Pick<Version, 'sha256' | 'doc'> & Partial<Version>): void {
    this.base = version.sha256;
    this.saved = version.doc;
    if (version.mtime !== undefined) this.mtime = version.mtime;
    if (version.secret !== undefined) this.secret = version.secret;
    if (version.canWrite !== undefined) this.canWrite = version.canWrite;
  }

  /** Whether an editor shows it or not. */
  apply(spec: TransactionSpec): void {
    if (this.view) { this.view.dispatch(spec); return; }
    const { state, changes } = this.state.update(spec);
    this.state = state;
    this.scroll = this.scroll?.map(changes);                          // or he would come back to another line
  }
}
