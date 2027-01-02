import type { EditorView } from '@codemirror/view';
import { isPhone, toast } from '../../../core/index.ts';
import { copyText } from '../../terminal/lib/copy.ts';

/** Cut, copy and paste for the menu. The system's own menu over marked text does the same; not every window of Telegram has one. */

const marked = ({ state }: EditorView): string => state.selection.ranges.filter(({ empty }) => !empty).map(({ from, to }) => state.sliceDoc(from, to)).join('\n');

export const copy = (view: EditorView): Promise<boolean> => copyText(marked(view));

/** What he can still do by hand when the browser does not let the app: a finger on a phone, the keys on a computer. */
const byHand = (choose: string, key: string): string => (isPhone ? `Hold a finger on the text and choose ${choose}.` : `Press Ctrl ${key} in the text.`);

export async function cut(view: EditorView): Promise<void> {
  const text = marked(view);
  // What is cut away must be in the clipboard.
  if (!await copyText(text, 'Copied.', `This app may not write the clipboard, so nothing was cut. ${byHand('Cut', 'X')}`)) return;
  // The browser may have asked him first, and what is marked by now is not in the clipboard.
  if (!view.state.readOnly && marked(view) === text) view.dispatch(view.state.replaceSelection(''), { userEvent: 'delete.cut', scrollIntoView: true });
}

export async function paste(view: EditorView): Promise<void> {
  if (view.state.readOnly) return;
  let text: string;
  try { text = await navigator.clipboard.readText(); } catch { toast(`This app may not read the clipboard. ${byHand('Paste', 'V')}`, 'warn'); return; }
  if (!text) { toast('The clipboard holds no text.'); return; }
  if (view.state.readOnly) return;                                // Claude or he may have changed the right to write while the browser asked
  view.dispatch(view.state.replaceSelection(view.state.toText(text)), { userEvent: 'input.paste', scrollIntoView: true });
}
