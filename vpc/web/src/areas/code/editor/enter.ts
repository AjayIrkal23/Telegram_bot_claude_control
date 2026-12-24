import { runScopeHandlers, type EditorView } from '@codemirror/view';

type WithContext = HTMLElement & { editContext?: unknown };

/**
 * Enter of a phone's keyboard, at once. In Chrome on Android CodeMirror 6.44 waits with it for the next frame and drops it when a letter has come in the same one: it was made
 * for a time when the page changed under it. Through an EditContext every letter is in the text already, so there is nothing to wait for, and a slow phone, whose
 * frames are long, loses no line break. Seen on 23 December 2026; `check.mjs quick` shows it without this.
 */
export function enterAtOnce(box: HTMLElement, view: EditorView): () => void {
  const run = (event: Event, key: KeyboardEvent) => {
    if (!(view.contentDOM as WithContext).editContext || !view.contentDOM.contains(event.target as Node)) return;
    if (!runScopeHandlers(view, key, 'editor')) return;
    event.preventDefault();
    event.stopImmediatePropagation();
  };
  const press = (event: KeyboardEvent) => { if (event.key === 'Enter' && event.keyCode === 13) run(event, event); };
  // Some keyboards say no key and only what is to happen.
  const input = (event: InputEvent) => {
    if (event.inputType === 'insertParagraph' || event.inputType === 'insertLineBreak') run(event, new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13 } as KeyboardEventInit));
  };
  box.addEventListener('keydown', press, true);
  box.addEventListener('beforeinput', input, true);
  return () => { box.removeEventListener('keydown', press, true); box.removeEventListener('beforeinput', input, true); };
}
