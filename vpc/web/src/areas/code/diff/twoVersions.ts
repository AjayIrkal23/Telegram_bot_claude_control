import { unifiedMergeView } from '@codemirror/merge';
import type { Extension, Text } from '@codemirror/state';
import { ViewPlugin } from '@codemirror/view';
import { hangOf, wrapped } from '../editor/parts.ts';
import { within } from '../lib/compare.ts';
import type { Shape } from '../lib/shape.ts';

export const DIFF = within(500);

/** The old lines above the present ones are drawn by the library, which takes no decoration for them: they get their hanging indent as soon as they stand there. */
const hangingOld = ViewPlugin.define((view) => {
  const hang = () => {
    for (const line of view.contentDOM.querySelectorAll<HTMLElement>('.cm-deletedChunk .cm-deletedLine:not([style])')) {
      const by = hangOf(line.textContent ?? '');
      line.style.cssText = `text-indent: calc(-1 * ${by}); padding-left: ${by}`;
    }
  };
  queueMicrotask(hang);                    // the first lines are drawn after the plugins are made
  return { docViewUpdate: hang };
});

/** The PC's version above his own, piece by piece, in the editor itself: he goes on writing in it, and Undo knows every step. */
export function besideHis(original: Text, pc: string): Extension {
  const merge = unifiedMergeView({
    original, diffConfig: DIFF,
    mergeControls: (type, action) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = type === 'reject' ? `Take ${pc}'s` : 'Keep mine';
      button.onmousedown = (event) => event.preventDefault();          // the cursor, and with it the keyboard of a phone, stays
      button.onclick = action;
      return button;
    },
  });
  // Broken lines also on a computer: a text that had been scrolled sideways took the two answers of each piece out of the window.
  return [merge, wrapped, hangingOld];
}

const ENDS = { '\n': 'LF', '\r\n': 'CRLF' };
/** Two versions with the same lines: what is different all the same, as the end of a sentence, or ''. git counts such a file as changed. */
export function besidesLines(was: Shape, now: Shape, renamed: boolean): string {
  const found = [
    was.eol === now.eol ? '' : `its line ends (${ENDS[was.eol]} before, ${ENDS[now.eol]} now)`,
    was.bom === now.bom ? '' : `the mark at its beginning (${now.bom ? 'new' : 'gone'})`,
    renamed ? 'its name' : '',
  ].filter(Boolean);
  return found.join(' and ');
}

/** Only to look at: without buttons, with what is the same folded away. */
export const FOLDED = { margin: 3, minSize: 6 };
export const inOneColumn = (original: Text): Extension =>
  [unifiedMergeView({ original, diffConfig: DIFF, mergeControls: false, collapseUnchanged: FOLDED }), hangingOld];
