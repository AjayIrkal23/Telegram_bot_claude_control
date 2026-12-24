import type { EditorView } from '@codemirror/view';
import { toast } from '../../../core/index.ts';
import { copyText } from '../../terminal/lib/copy.ts';

/** Cut, copy and paste for the menu. The system's own menu over marked text does the same; not every window of Telegram has one. */

const marked = ({ state }: EditorView): string => state.selection.ranges.filter(({ empty }) => !empty).map(({ from, to }) => state.sliceDoc(from, to)).join('\n');

export const copy = (view: EditorView): Promise<void> => copyText(marked(view));

export async function cut(view: EditorView): Promise<void> {
  const text = marked(view);
  await copyText(text);
  if (text && !view.state.readOnly) view.dispatch(view.state.replaceSelection(''), { userEvent: 'delete.cut', scrollIntoView: true });
}

export async function paste(view: EditorView): Promise<void> {
  if (view.state.readOnly) return;
  let text: string;
  try { text = await navigator.clipboard.readText(); } catch { toast('This app may not read the clipboard. Hold a finger on the text and choose Paste.', 'warn'); return; }
  if (!text) { toast('The clipboard holds no text.'); return; }
  view.dispatch(view.state.replaceSelection(view.state.toText(text)), { userEvent: 'input.paste', scrollIntoView: true });
}
