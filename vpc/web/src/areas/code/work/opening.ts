import type { Text } from '@codemirror/state';
import type { ViewUpdate } from '@codemirror/view';
import { isPhone, VpcError } from '../../../core/index.ts';
import { speaking } from '../editor/parts.ts';
import { newState } from '../editor/setup.ts';
import { indentOf, languageOf, loadLanguage } from '../lib/languages.ts';
import { changesTo, take } from '../lib/shape.ts';
import type { Opened, Place } from '../types/code.ts';
import type { Desk } from './desk.ts';
import { asError } from './error.ts';
import { versionOf, type OpenFile } from './file.ts';
import { add } from './tabs.ts';

/** From a path to a text that he can write in. */

const isApple = (): boolean => isPhone && !/Android/i.test(navigator.userAgent);
const nameOf = (path: string): string => path.slice(Math.max(path.lastIndexOf('/'), path.lastIndexOf('\\')) + 1);

/** A path that he tapped somewhere. A folder becomes the project; what cannot be opened stands there as a tab that says why. */
export async function arrive(desk: Desk, path: string, { root = false, place, folder }: { root?: boolean; place?: Place; folder?: boolean } = {}): Promise<void> {
  const known = desk.find(path, root) ?? (folder === false ? add(desk, path, root) : undefined);
  if (known) { await desk.show(known, place); return; }
  if (folder === false) return;                                 // twelve files with changes are open
  let opened: Opened | VpcError;
  desk.arriving = true;
  desk.changed();
  try {
    const answer = await desk.calls.open(path, root);
    if (answer.dir) { desk.choose(answer.project); return; }
    opened = answer;
  } catch (failed) { opened = asError(failed); } finally { desk.arriving = false; desk.changed(); }
  if (opened instanceof VpcError && opened.code === 'locked') throw opened;
  const file = desk.find(path, root) ?? add(desk, path, root);
  if (!file) return;
  if (place) file.place = place;
  if (opened instanceof VpcError) fail(desk, file, opened); else await fill(desk, file, opened);
  await desk.show(file, file.view ? place : undefined);
}

export async function read(desk: Desk, file: OpenFile): Promise<void> {
  file.phase = 'reading';
  desk.changed();
  try {
    const opened = await desk.calls.open(file.path, file.root);
    if (opened.dir) throw new VpcError('refused', 'That is a folder now.');
    await fill(desk, file, opened);
  } catch (failed) { fail(desk, file, asError(failed)); }
  desk.changed();
}

/** The text is there. A draft of it lies over it, as his own change that Undo takes back. */
async function fill(desk: Desk, file: OpenFile, opened: Opened): Promise<void> {
  await desk.ready;
  const now = versionOf(opened);
  file.project = opened.project;
  write(desk, file, now.doc, now.canWrite);
  file.shape = now.shape;
  file.since(now);
  file.phase = 'open';
  file.trouble = null;
  const draft = desk.drafts.taken(file);
  if (draft) {
    const { doc, shape } = take(draft.text);
    if (!doc.eq(now.doc)) {
      file.shape = shape;
      file.apply({ changes: changesTo(now.doc, doc) });
    }
    if (file.dirty && draft.sha256 !== now.sha256) {
      file.base = draft.sha256;
      file.saved = null;
      file.trouble = { kind: 'changed', theirs: now, kept: false };
    }
    desk.drafts.note(file);                     // it goes when it is what the PC has
  }
  if (file === desk.active && file.project) desk.choose(file.project);
}

/** The file is gone, or not to be read any more. A text of his that waits here is not. */
function fail(desk: Desk, file: OpenFile, error: VpcError): void {
  if (error.code === 'locked') { file.phase = 'waiting'; return; }                // the page reads it after the unlock
  const gone = error.code === 'not_found';
  const draft = gone || error.code === 'refused' ? desk.drafts.taken(file) : null;
  if (!draft) { file.phase = 'failed'; file.error = error; return; }
  const { doc, shape } = take(draft.text);
  write(desk, file, doc, true);
  Object.assign(file, { phase: 'open', shape, base: draft.sha256, saved: null, trouble: gone ? { kind: 'gone' } : { kind: 'unreadable', error } });
}

function write(desk: Desk, file: OpenFile, doc: Text, canWrite: boolean): void {
  const name = nameOf(file.path);
  file.language = languageOf(name, doc.line(1).text);
  const host = {
    name: `${name} on ${desk.pc}`, updated: (update: ViewUpdate) => desk.updated(file, update),
    finder: (box: HTMLElement | null) => { if (box) desk.finders.set(file, box); else desk.finders.delete(file); queueMicrotask(() => desk.bell.ring()); },
  };
  file.state = newState(doc, { canWrite, unit: indentOf(doc.iterLines(), file.language), host, device: { touch: isPhone, apple: isApple() } });
  void speak(desk, file, file.language);
}

/** The colours of a language come after the text. */
export async function speak(desk: Desk, file: OpenFile, language: string): Promise<void> {
  file.language = language;
  desk.bell.ring();
  const support = await loadLanguage(language);
  if (file.language === language) file.apply({ effects: speaking(support) });
}

/** Where a link leads. What cannot be read opens as a file, and its tab says why. */
export async function leads(desk: Desk, path: string): Promise<'folder' | 'file'> {
  try { return (await desk.calls.open(path, false)).dir ? 'folder' : 'file'; } catch { return 'file'; }
}
