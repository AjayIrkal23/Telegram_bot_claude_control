import { EditorState } from '@codemirror/state';
import { EditorView } from '@codemirror/view';
import { afterEach, expect, it, vi } from 'vitest';
import { toasts } from '../../../core/state/overlays.ts';
import { readClient } from '../../../core/telegram/telegram.ts';
import { cut, paste } from './clipboard.ts';
import { changeable, writable } from './parts.ts';

let view: EditorView;
const open = (doc: string) => { view = new EditorView({ parent: document.body, state: EditorState.create({ doc, extensions: changeable(true, '  ') }) }); };
const text = () => view.state.doc.toString();
const mark = (from: number, to: number) => view.dispatch({ selection: { anchor: from, head: to } });
/** A clipboard that asks him first: what it does comes when he has allowed it. */
function asking(answer: string) {
  let allow = () => {};
  const asked = vi.fn(() => new Promise<string>((done) => { allow = () => done(answer); }));
  vi.stubGlobal('navigator', { clipboard: { writeText: asked, readText: asked } });
  return { asked, allow: () => allow() };
}
afterEach(() => { view.destroy(); vi.unstubAllGlobals(); vi.restoreAllMocks(); readClient(); toasts.set([]); });

const denied = () => Promise.reject(new Error('denied'));
const said = () => toasts.get().map((line) => line.text);

it('a clipboard that is shut tells him the keys on a computer and the finger on a phone', async () => {
  open('one');
  vi.stubGlobal('navigator', { userAgent: 'X11; Linux', clipboard: { readText: denied, writeText: denied } });
  document.execCommand = vi.fn(() => false);
  readClient();
  mark(0, 3);
  await paste(view);
  await cut(view);
  expect(said()).toEqual([
    'This app may not read the clipboard. Press Ctrl V in the text.',
    'This app may not write the clipboard, so nothing was cut. Press Ctrl X in the text.',
  ]);
  toasts.set([]);
  vi.stubGlobal('navigator', { userAgent: 'Android', clipboard: { readText: denied } });
  readClient();
  await paste(view);
  expect(said()).toEqual(['This app may not read the clipboard. Hold a finger on the text and choose Paste.']);
});

it('Cut takes nothing away when this window may not write the clipboard', async () => {
  open('keep me');
  vi.stubGlobal('navigator', { clipboard: { writeText: () => Promise.reject(new Error('denied')) } });
  document.execCommand = vi.fn(() => false);
  mark(0, 4);
  await cut(view);
  expect(text()).toBe('keep me');
  vi.stubGlobal('navigator', { clipboard: { writeText: () => Promise.resolve() } });
  await cut(view);
  expect(text()).toBe(' me');
});

it('Cut takes away only what it has copied, also when he marks something else while the browser asks whether it may', async () => {
  open('one two');
  const { asked, allow } = asking('');
  mark(0, 3);
  const cutting = cut(view);
  mark(4, 7);
  allow();
  await cutting;
  expect([asked.mock.calls, text()]).toEqual([[['one']], 'one two']);
});

it('Paste writes nothing into a file that may not be written any more when the browser has asked', async () => {
  open('one');
  const { allow } = asking('two ');
  const pasting = paste(view);
  view.dispatch({ effects: writable(false) });
  allow();
  await pasting;
  expect(text()).toBe('one');
  view.dispatch({ effects: writable(true) });
  const again = paste(view);
  allow();
  await again;
  expect(text()).toBe('two one');
});
