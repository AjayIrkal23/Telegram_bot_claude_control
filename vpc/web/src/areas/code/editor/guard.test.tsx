import { getSearchQuery, openSearchPanel, setSearchQuery } from '@codemirror/search';
import { EditorView } from '@codemirror/view';
import { act as settle, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { take } from '../lib/shape.ts';
import { AT, FakeDisk } from '../testing/disk.ts';
import { agent, editorOf, flush, openPage, press, useLayout } from '../testing/page.tsx';
import { closeDesks } from '../work/desk.ts';
import { queryOf } from './find.ts';
import { newState } from './setup.ts';

/** On a text with the long line this one never comes to an end; the line here only stands for it, so that a fault does not stop the test. */
const ENDLESS = '(\\w+\\s?)+$';
const LONG = 'long';
const exec = RegExp.prototype.exec;
/** Every time the page itself runs that expression on such a text. */
let run: string[] = [];

afterEach(() => { closeDesks(); agent(); vi.restoreAllMocks(); vi.unstubAllGlobals(); RegExp.prototype.exec = exec; });

/** A worker like the real one, and a watch on what the page runs. */
function arrange(): void {
  run = [];
  vi.stubGlobal('Worker', class {
    onmessage: (() => void) | null = null;
    over = false;
    postMessage({ source, text }: { source: string; text: string }) { if (source !== ENDLESS || !text.includes(LONG)) setTimeout(() => { if (!this.over) this.onmessage?.(); }, 5); }
    terminate() { this.over = true; }
  });
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:', revokeObjectURL: () => {} }));
  RegExp.prototype.exec = function watched(this: RegExp, text: string) {
    if (this.source === ENDLESS && text.includes(LONG)) run.push(text);
    return exec.call(this, text);
  };
}
const click = async (name: string | RegExp) => {
  const button = await screen.findByRole('button', { name });
  await settle(async () => { fireEvent.click(button); });
};
const field = () => screen.getByRole<HTMLInputElement>('textbox', { name: 'Find' });
const query = () => getSearchQuery(editorOf().state);
const next = () => screen.getByRole<HTMLButtonElement>('button', { name: 'Next' }).disabled;
const byExpression = async (value: string) => {
  await click(/^Find in this file/);
  await click('Replace and more');
  await click('Regular expression');
  await settle(async () => { fireEvent.change(field(), { target: { value } }); });
};

it('an expression that was accepted is held back in the step in which Claude writes a line on which it never ends, and comes back when that line is gone', async () => {
  useLayout();
  arrange();
  const view = await openPage({ disk: new FakeDisk({ [AT]: 'one two\nend\n' }) });
  await byExpression(ENDLESS);
  // `\s` goes over the end of a line, so both lines are one place.
  await waitFor(() => expect([query().valid, screen.queryByText('1 of 1') !== null]).toEqual([true, true]));
  view.disk.write(AT, `one ${LONG}\nend\n`);
  await view.tells();
  expect(await screen.findByText('Too slow', {}, { timeout: 5000 })).toBeTruthy();
  expect([query().search, query().valid, next(), run]).toEqual([ENDLESS, false, true, []]);
  view.disk.write(AT, 'one two\nthree\nend\n');
  await view.tells();
  await waitFor(() => expect([query().valid, next(), screen.queryByText('Too slow')]).toEqual([true, false, null]));
  expect(run).toEqual([]);
});

it('after Ctrl F a marked text that is such an expression is not run before it has been tried', async () => {
  useLayout();
  arrange();
  await openPage({ disk: new FakeDisk({ [AT]: `${ENDLESS}\none ${LONG}\n` }) });
  await byExpression('one');
  await waitFor(() => expect(query().valid).toBe(true));
  await settle(async () => { editorOf().focus(); editorOf().dispatch({ selection: { anchor: 0, head: ENDLESS.length } }); });
  await press('f', { ctrlKey: true }, editorOf().contentDOM);
  await flush(20);
  // The signs count as themselves then, so it is found once, where it stands.
  await waitFor(() => expect([field().value, query().valid, screen.queryByText('1 of 1') !== null]).toEqual(['\\(\\\\w\\+\\\\s\\?\\)\\+\\$', true, true]));
  expect(run).toEqual([]);
});

const made: EditorView[] = [];
const host = { name: 'a.ts on mercy', updated: () => {}, finder: () => {} };
const editor = (text: string) => {
  const view = new EditorView({ parent: document.body, state: newState(take(text).doc, { canWrite: true, unit: '  ', host, device: { touch: false, apple: false } }) });
  made.push(view);
  return view;
};
const seek = (view: EditorView, search: string, regexp = true) => {
  openSearchPanel(view);
  view.dispatch({ effects: setSearchQuery.of(queryOf({ search, replace: '', caseSensitive: false, wholeWord: false, regexp })) });
};
const held = (view: EditorView) => !getSearchQuery(view.state).valid;
afterEach(() => { made.splice(0).forEach((view) => view.destroy()); });

it('two texts side by side do not give up each other’s try, and a text that no editor shows is tried when one does', async () => {
  arrange();
  const [left, right] = [editor('one two\n'), editor('three four\n')];
  seek(left, ENDLESS);
  seek(right, ENDLESS);
  expect([held(left), held(right)]).toEqual([true, true]);
  await waitFor(() => expect([held(left), held(right)]).toEqual([false, false]));
  // Claude writes a tab that is not in front (work/file.ts, `apply`).
  const state = left.state.update({ changes: { from: 0, insert: 'five\n' } }).state;
  expect(getSearchQuery(state).valid).toBe(false);
  left.destroy();
  const again = new EditorView({ parent: document.body, state });
  made.push(again);
  await waitFor(() => expect(held(again)).toBe(false));
});

it('what is no expression is never held back, and no worker is asked about it', () => {
  arrange();
  const asked = vi.fn();
  vi.stubGlobal('Worker', class { postMessage = asked; terminate() {} });
  const view = editor('one two\n');
  seek(view, 'one', false);
  view.dispatch({ changes: { from: 0, insert: 'x' } });
  expect([held(view), asked.mock.calls.length]).toEqual([false, 0]);
});
