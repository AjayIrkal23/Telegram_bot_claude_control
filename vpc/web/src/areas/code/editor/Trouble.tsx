import { goToNextChunk, goToPreviousChunk } from '@codemirror/merge';
import { IconChevronDown, IconChevronUp } from '@tabler/icons-react';
import { Button, formatTime, isPhone } from '../../../core/index.ts';
import { besidesLines } from '../diff/twoVersions.ts';
import { brief } from '../../files/lib/refs.ts';
import type { Ask } from '../types/page.ts';
import type { Desk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';
import { compare, endCompare, keepMine, save, takeTheirs } from '../work/versions.ts';
import css from './editor.module.css';

/** One line above the text: what is on the PC is not what he began from. Nothing is decided without him. */
export function Trouble({ desk, file, name, ask }: { desk: Desk; file: OpenFile; name: string; ask: Ask }) {
  const { trouble, comparing } = file;
  const { pc } = desk;
  const newer = trouble?.kind === 'changed' && trouble.theirs !== comparing;
  // A file that is gone or cannot be read any more says so, also while he compares; both texts stay below.
  if (comparing && (!trouble || trouble.kind === 'changed')) {
    // On a phone he only wants to look: a cursor in the text would bring up the keyboard and take the bars away.
    const step = (command: typeof goToNextChunk) => () => { if (file.view) { command(file.view); if (!isPhone) file.view.focus(); } };
    const unseen = besidesLines(file.shape, comparing.shape, false);        // what no colour shows, and Save mine writes back as it was
    return (
      <div className={css.trouble} role="group" aria-label={`${name}: yours and that of ${pc}`}>
        <p>{newer ? `It was changed on ${pc} once more, at ${formatTime(trouble.theirs.mtime)}.` : `Red, above, is on ${pc} since ${formatTime(comparing.mtime)}; green is yours, below.`}
          {!newer && unseen && ` The two also differ in ${unseen}; Save mine keeps yours.`}</p>
        {!newer && (
          <div className={css.steps}>
            <Button kind="plain" icon={IconChevronUp} label="Previous change" onClick={step(goToPreviousChunk)} />
            <Button kind="plain" icon={IconChevronDown} label="Next change" onClick={step(goToNextChunk)} />
          </div>
        )}
        <div className={css.answers}>
          {newer ? <Button kind="primary" onClick={() => compare(desk, file)}>Show the new one</Button>
            : <Button kind="primary" disabled={!file.canWrite} busy={file.saving} onClick={() => save(desk, file)}>Save mine</Button>}
          <Button onClick={() => takeTheirs(desk, file)}>{`Take ${pc}'s`}</Button>
          <Button onClick={() => endCompare(desk, file)}>Go on writing</Button>
        </div>
      </div>
    );
  }
  if (!trouble || (trouble.kind === 'changed' && trouble.kept)) return null;
  const short = brief(name);          // a whole long name would take the place of the text on a phone
  return (
    <div className={css.trouble} role="alert">
      <p>{trouble.kind === 'changed' ? `${short} was changed on ${pc} at ${formatTime(trouble.theirs.mtime)}.`
        : trouble.kind === 'gone' ? `${short} is gone on ${pc}.` : `${short} cannot be read on ${pc} any more. ${trouble.error.msg}`}</p>
      <div className={css.answers}>
        {trouble.kind === 'changed' && (
          <>
            <Button kind="primary" onClick={() => compare(desk, file)}>Compare</Button>
            <Button onClick={() => takeTheirs(desk, file)}>{`Take ${pc}'s`}</Button>
            <Button onClick={() => keepMine(desk, file)}>Keep mine</Button>
          </>
        )}
        {trouble.kind === 'gone' && <Button kind="primary" busy={file.saving} onClick={() => save(desk, file)}>Save it again</Button>}
        {trouble.kind !== 'changed' && <Button onClick={() => (file.dirty ? ask({ kind: 'close', file }) : desk.remove(file))}>Close</Button>}
      </div>
    </div>
  );
}
