import { isolateHistory } from '@codemirror/commands';
import { Transaction } from '@codemirror/state';
import { flash, merging, writable } from '../editor/parts.ts';
import { ROOT_LIMIT } from '../lib/calls.ts';
import { changesTo, sha256, tooLong } from '../lib/shape.ts';
import type { Desk } from './desk.ts';
import { asError } from './error.ts';
import { versionOf, type OpenFile, type Version } from './file.ts';

/**
 * Two write in the same file: he here, Claude on the PC (ui-code.md 5). Two rules hold everywhere: nothing that he typed goes away without him, and `base`
 * only ever moves to a version that he has had before his eyes. The PC refuses a saving over any other one.
 */

/** Makes his text the one of the PC. `his`: he wanted it, so that Undo brings his own back. */
function become(desk: Desk, file: OpenFile, version: Version, his: boolean): void {
  const changes = changesTo(file.state.doc, version.doc);
  file.since(version);
  file.shape = version.shape;
  file.trouble = null;
  file.comparing = null;
  // What he reads stays where it is. The editor's own anchor is lost when another change comes in the same frame, as the marks since the last commit do.
  const place = file.view?.scrollSnapshot().map(changes);
  file.apply({
    // Tinted is what came from elsewhere without him; what he took himself is not.
    changes, effects: [...(his ? [] : [flash.of(changes)]), merging.reconfigure([]), writable(version.canWrite), ...(place ? [place] : [])],
    annotations: his ? isolateHistory.of('full') : [Transaction.addToHistory.of(false), Transaction.remote.of(true)],
  });
  desk.keepDraft(file);
}

/**
 * Reads the file again and settles what that means. The topic only says that something is different; what counts is what is read here. Whoever asks while an answer is on
 * its way waits for one that the PC gives after that: the older one may be from before the change he asks about (orders.test.ts).
 */
export function look(desk: Desk, file: OpenFile): Promise<void> {
  if (file.phase !== 'open') return Promise.resolve();
  file.lookAgain = Boolean(file.looking);
  file.looking ??= read(desk, file);
  return file.looking;
}

async function read(desk: Desk, file: OpenFile): Promise<void> {
  let settles: () => void;
  let base: string;
  do {
    file.lookAgain = false;
    ({ base } = file);
    try {
      const opened = await desk.calls.open(file.path, file.root);
      // While the phone's keyboard still works on a word nothing may be changed under it.
      while (file.view?.composing) await new Promise((done) => { setTimeout(done, 200); });
      settles = () => { if (opened.dir) gone(file); else settle(desk, file, versionOf(opened)); };
    } catch (failed) {
      const error = asError(failed);
      settles = () => {
        if (error.code === 'not_found') gone(file);
        else if (error.code === 'refused') file.trouble = { kind: 'unreadable', error };
        // Everything else is the line, not the file: the topic comes again.
      };
    }
  } while (file.lookAgain || file.base !== base);                 // a saving that went through in the meantime makes the answer an old one too
  file.looking = null;
  settles();
  desk.changed();
}

function gone(file: OpenFile): void {
  file.trouble = { kind: 'gone' };
  leaveCompare(file);
}

function settle(desk: Desk, file: OpenFile, now: Version): void {
  const { trouble, comparing } = file;
  const own = file.sent.find((one) => one.sha256 === now.sha256);
  if (own) { arrived(desk, file, { ...now, doc: own.doc }); return; }                         // a saving came through, its answer did not
  if (comparing && now.sha256 === comparing.sha256) { file.trouble = { kind: 'changed', theirs: comparing, kept: false }; return; }
  if (!comparing && now.sha256 === file.base) { file.trouble = null; return; }
  if (trouble?.kind === 'changed' && trouble.theirs.sha256 === now.sha256) return;
  if (!comparing && (!file.dirty || now.doc.eq(file.state.doc))) { become(desk, file, now, false); return; }
  file.trouble = { kind: 'changed', theirs: now, kept: false };
}

/** The PC holds a text of his now, and it is the one that he sees or an earlier one of it. */
function arrived(desk: Desk, file: OpenFile, saved: Pick<Version, 'sha256' | 'doc'> & Partial<Version>): void {
  file.sent = [];
  file.since(saved);
  file.trouble = null;
  file.wrong = '';
  leaveCompare(file);
  desk.keepDraft(file);
}

/** [Compare]: both stand there, piece by piece. */
export function compare(desk: Desk, file: OpenFile): void {
  if (file.trouble?.kind !== 'changed') return;
  file.comparing = file.trouble.theirs;
  file.apply({ effects: merging.reconfigure(desk.beside(file.comparing.doc, file)) });
  desk.changed();
}

function leaveCompare(file: OpenFile): void {
  if (!file.comparing) return;
  file.comparing = null;
  file.apply({ effects: merging.reconfigure([]) });
}

/** Back from comparing without saving: he has seen that version, so his text stands on it now. */
export function endCompare(desk: Desk, file: OpenFile): void {
  const seen = file.comparing;
  if (!seen) return;
  file.since(seen);
  if (file.trouble?.kind === 'changed' && file.trouble.theirs === seen) file.trouble = null;
  leaveCompare(file);
  desk.keepDraft(file);
  desk.changed();
}

/** [Take the PC's]. Undo brings his own text back. */
export function takeTheirs(desk: Desk, file: OpenFile): void {
  const theirs = file.comparing ?? (file.trouble?.kind === 'changed' ? file.trouble.theirs : null);
  if (!theirs) return;
  become(desk, file, theirs, true);
  desk.changed();
}

/** [Keep mine]: he goes on writing. Before it is saved he sees both. */
export function keepMine(desk: Desk, file: OpenFile): void {
  if (file.trouble?.kind === 'changed') file.trouble = { ...file.trouble, kept: true };
  desk.changed();
}

/** true: what is on the PC now is what he sees. */
export async function save(desk: Desk, file: OpenFile): Promise<boolean> {
  if (file.phase !== 'open') return false;
  if (file.saving) { file.saveAgain = true; return false; }
  const { trouble, base } = file;
  if (trouble?.kind === 'unreadable') { file.wrong = `Not saved: ${trouble.error.msg}`; desk.changed(); return false; }
  if (trouble?.kind === 'changed' && file.comparing !== trouble.theirs) { compare(desk, file); return false; }
  if (!file.dirty && !trouble && !file.comparing) return true;
  // The text, and what it goes over, are those of this moment.
  const { doc } = file.state;
  const { text } = file;
  const over = trouble?.kind === 'gone' ? '' : file.comparing?.sha256 ?? base;
  file.wrong = tooLong(text, file.root ? ROOT_LIMIT : undefined);
  if (file.wrong) { desk.changed(); return false; }
  file.saving = true;
  desk.changed();
  const own = { sha256: '', doc };
  const forget = () => { file.sent = file.sent.filter((one) => one !== own); };
  try {
    own.sha256 = await sha256(text);
    file.sent = [...file.sent.slice(-3), own];
    const { sha256: now, secret, mtime = Math.floor(Date.now() / 1000) } = await desk.calls.save(file.path, text, over, file.root);
    arrived(desk, file, { sha256: now, secret, mtime, doc });
    return !file.dirty;
  } catch (failed) {
    const error = asError(failed);
    if (error.code === 'busy' || error.code === 'not_found') {
      forget();
      if (error.code === 'not_found' && trouble?.kind === 'gone') file.wrong = `Not saved: the folder is gone on ${desk.pc} too.`;
      else await look(desk, file);
      const nothingNew = !file.trouble || (file.trouble.kind === 'changed' && file.trouble.theirs === file.comparing);
      // The version in the way was his own, from a saving whose answer got lost.
      if (file.base !== base && !file.trouble && file.dirty) file.saveAgain = true;
      // It is gone again, or nobody could look: there is nothing to show him, so it is said.
      else if (file.base === base && nothingNew && (file.dirty || file.comparing)) file.wrong ||= `Not saved: it was just being changed on ${desk.pc}. Save again.`;
    } else {
      if (error.code === 'refused' || error.code === 'bad_args') forget();
      file.wrong = error.code === 'offline' ? silent(desk) : `Not saved: ${error.msg || `${desk.pc} could not do it.`}`;
    }
    return false;
  } finally {
    file.saving = false;
    desk.changed();
    if (file.saveAgain) { file.saveAgain = false; void save(desk, file); }
  }
}

const silent = ({ pc }: Desk): string => `Not saved: ${pc} does not answer.`;
/** The PC answers again: no line says any more that it does not, and what only its silence kept from him can be read. */
export function answers(desk: Desk): void {
  for (const file of desk.files) {
    if (file.wrong === silent(desk)) file.wrong = '';
    if (file.phase === 'failed' && file.error?.code === 'offline') file.phase = 'waiting';
  }
  desk.changed();
}

/** What the topic `code_files` says. A file that is being saved is left alone: its next row counts. */
export function heard(desk: Desk, rows: { path: string; sha256?: string; gone?: true }[]): void {
  for (const { path, sha256: now, gone: isGone } of rows) {
    const file = desk.find(path);
    if (!file || file.phase !== 'open' || file.saving || file.looking) continue;
    const { trouble, comparing } = file;
    let known = comparing?.sha256 ?? file.base;
    if (trouble?.kind === 'changed') known = trouble.theirs.sha256;
    const same = isGone ? trouble?.kind === 'gone' : now === known && (!trouble || trouble.kind === 'changed');
    // Too large or not to be read has no sum: once told, it is not asked for again and again.
    if (!same && !(now === '' && trouble?.kind === 'unreadable')) void look(desk, file);
  }
}
