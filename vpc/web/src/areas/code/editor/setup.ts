import { closeBrackets, closeBracketsKeymap } from '@codemirror/autocomplete';
import { defaultKeymap, history, historyKeymap } from '@codemirror/commands';
import { bracketMatching, foldGutter, foldKeymap, indentOnInput } from '@codemirror/language';
import { highlightSelectionMatches, search, selectNextOccurrence, selectSelectionMatches } from '@codemirror/search';
import { EditorState, type Extension, type Text } from '@codemirror/state';
import {
  crosshairCursor, drawSelection, dropCursor, EditorView, highlightActiveLine, highlightActiveLineGutter, highlightSpecialChars, keymap, lineNumbers, rectangularSelection,
  type ViewUpdate,
} from '@codemirror/view';
import { plainSigns, tabKey } from './commands.ts';
import { guarded } from './guard.ts';
import { oneStepIn } from './indent.ts';
import { look } from './look.ts';
import { changeable, flashes } from './parts.ts';
import { since } from './since.ts';

export type Host = {
  /** What it is called for whoever cannot see it. */
  name: string;
  updated(update: ViewUpdate): void;
  /** The box above the text in which our own find bar stands, or null when it is closed. */
  finder(box: HTMLElement | null): void;
};
export type Device = { touch: boolean; apple: boolean };

/**
 * On a phone the system draws cursor and handles itself, so that marking with a finger is what he knows. On an iPhone the editor has to draw them, or a selection that
 * reaches out of view breaks off. The rest is a computer's: several cursors, a box with Alt.
 */
const hands = ({ touch, apple }: Device): Extension =>
  (touch ? [apple ? drawSelection() : [], plainSigns(apple)] : [drawSelection(), dropCursor(), EditorState.allowMultipleSelections.of(true), rectangularSelection(), crosshairCursor()]);

const finding = (host: Host) => [guarded, search({
  top: true, literal: true,
  createPanel: () => {
    const dom = document.createElement('div');
    return { dom, top: true, mount: () => host.finder(dom), destroy: () => host.finder(null) };
  },
})];

/** Undo goes back to the opening, but no further than this many steps. */
const STEPS = 5000;

export function newState(doc: Text, { canWrite, unit, host, device }: { canWrite: boolean; unit: string; host: Host; device: Device }): EditorState {
  return EditorState.create({
    doc,
    extensions: [
      lineNumbers(), foldGutter({ openText: '⌄', closedText: '›' }), highlightActiveLine(), highlightActiveLineGutter(), highlightSpecialChars(),
      history({ minDepth: STEPS }), hands(device), oneStepIn, indentOnInput(), bracketMatching(), closeBrackets(),
      highlightSelectionMatches({ minSelectionLength: 2, maxMatches: 500 }), finding(host), changeable(canWrite, unit), flashes, since, look,
      // Marking and moving the cursor belong to the editor, everything that belongs to the page (Ctrl S, F, G, P) to the page: CodePage.tsx.
      keymap.of([
        tabKey, ...closeBracketsKeymap, { key: 'Mod-d', run: selectNextOccurrence, preventDefault: true }, { key: 'Mod-Shift-l', run: selectSelectionMatches },
        ...defaultKeymap, ...historyKeymap, ...foldKeymap,
      ]),
      EditorView.contentAttributes.of({ 'aria-label': host.name, autocapitalize: 'off', autocorrect: 'off', autocomplete: 'off', spellcheck: 'false', 'data-gramm': 'false' }),
      EditorView.updateListener.of((update) => host.updated(update)),
    ],
  });
}
