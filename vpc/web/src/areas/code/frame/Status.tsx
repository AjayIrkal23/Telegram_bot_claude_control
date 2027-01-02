import { useLinkState } from '../../../core/index.ts';
import { useBell } from '../work/bell.ts';
import type { Desk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';
import type { Git } from '../types/code.ts';
import { unitOf } from './texts.ts';
import css from './bars.module.css';

/** What became of his last saving, in the PC's words; "Saved" only when the PC has said so. */
export function stateOf(desk: Desk, file: OpenFile): { text: string; bad?: boolean } {
  const { pc } = desk;
  if (file.saving) return { text: 'Saving' };
  if (file.wrong && (file.dirty || file.trouble || file.comparing)) return { text: file.wrong, bad: true };        // after an Undo there is nothing left to save
  if (!file.canWrite) return { text: 'Only to read' };
  if (file.trouble?.kind === 'changed' && file.trouble.kept) return { text: `Not saved. ${pc} has another version`, bad: true };        // else the line above the text says it
  if (!file.dirty && !file.trouble) return { text: 'Saved' };           // never beside "the file is gone"
  const why = { secret: '. No draft: this file holds a secret', root: '. No draft: it is not yours', today: '. No draft in a browser for today only', cannot: '. No draft: this browser keeps none' }[file.draft as string] ?? '';
  return { text: `Not saved${why}` };
}

/** `stateOf` and that the PC says nothing: with a keyboard open the page covers the app, and nothing else can tell him. */
export function useSaid(desk: Desk, file: OpenFile | null): { text: string; bad?: boolean } | null {
  const { state } = useLinkState();
  const says = file?.phase === 'open' ? stateOf(desk, file) : null;
  // What tells why this text is not saved, or why no draft of it is kept, stays.
  if (state !== 'offline' || (says && says.text !== 'Saved' && says.text !== 'Not saved')) return says;
  return { text: `${says?.text === 'Not saved' ? 'Not saved. ' : ''}${desk.pc} does not answer`, bad: true };
}

/** Where git stands, where the cursor stands, and whether it is saved. */
export function Status({ desk, git, onAbout }: { desk: Desk; git: Git | null; onAbout: () => void }) {
  useBell(desk.moved);
  const { current: file } = desk;
  const said = useSaid(desk, file);
  if (!file || file.phase === 'failed') return null;                              // what cannot be opened has nothing to say here: no empty strip
  if (file.phase !== 'open') return <div className={css.status} />;                // its place, so that the text does not move when it comes
  const { state } = file;
  const { head, from, to } = state.selection.main;
  const line = state.doc.lineAt(head);
  const says = said!;                                              // there is one for every open file
  return (
    <div className={css.status}>
      {git?.root && <span data-cut className={css.branch}>{git.branch}{git.ahead ? `, ${git.ahead} ahead` : ''}{git.behind ? `, ${git.behind} behind` : ''}</span>}
      <span role="status" data-cut title={says.text} data-bad={says.bad || undefined} className={css.saved}>{says.text}</span>
      <span>{`Line ${line.number}, column ${head - line.from + 1}${to > from ? `, ${(to - from).toLocaleString('en-GB')} marked` : ''}`}</span>
      {/* A press with the mouse or a finger leaves the cursor in the text. */}
      <button type="button" data-cut className={css.about} onMouseDown={(event) => event.preventDefault()} onClick={onAbout}>{`${unitOf(state)}, ${file.shape.eol === '\r\n' ? 'CRLF' : 'LF'}, ${file.language}`}</button>
    </div>
  );
}
