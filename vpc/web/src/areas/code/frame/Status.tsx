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
  if (file.wrong) return { text: file.wrong, bad: true };
  if (!file.canWrite) return { text: 'Only to read' };
  if (file.trouble?.kind === 'changed' && file.trouble.kept) return { text: `Not saved. ${pc} has another version`, bad: true };        // else the line above the text says it
  if (!file.dirty) return { text: 'Saved' };
  const why = { secret: '. No draft: this file holds a secret', root: '. No draft: it is not yours', today: '. No draft in a browser for today only', cannot: '. No draft: this browser keeps none' }[file.draft as string] ?? '';
  return { text: `Not saved${why}` };
}

/** Where git stands, where the cursor stands, and whether it is saved. */
export function Status({ desk, git, onAbout }: { desk: Desk; git: Git | null; onAbout: () => void }) {
  useBell(desk.moved);
  const { current: file } = desk;
  if (!file || file.phase !== 'open') return <div className={css.status} />;
  const { state } = file;
  const { head, from, to } = state.selection.main;
  const line = state.doc.lineAt(head);
  const says = stateOf(desk, file);
  return (
    <div className={css.status}>
      {git?.root && <span data-cut className={css.branch}>{git.branch}{git.ahead ? `, ${git.ahead} ahead` : ''}{git.behind ? `, ${git.behind} behind` : ''}</span>}
      <span role="status" data-cut title={says.text} data-bad={says.bad || undefined} className={css.saved}>{says.text}</span>
      <span>{`Line ${line.number}, column ${head - line.from + 1}${to > from ? `, ${(to - from).toLocaleString('en-GB')} marked` : ''}`}</span>
      {/* For the mouse. The same stands in the menu, where the keyboard finds it. */}
      <span data-cut className={css.about} onClick={onAbout}>{`${unitOf(state)}, ${file.shape.eol === '\r\n' ? 'CRLF' : 'LF'}, ${file.language}`}</span>
    </div>
  );
}
