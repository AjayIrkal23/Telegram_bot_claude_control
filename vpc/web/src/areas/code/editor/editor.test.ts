import { indentUnit } from '@codemirror/language';
import { findNext, getSearchQuery, openSearchPanel, replaceAll, replaceNext, setSearchQuery } from '@codemirror/search';
import { EditorSelection, Text } from '@codemirror/state';
import { EditorView, runScopeHandlers } from '@codemirror/view';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { loadLanguage } from '../lib/languages.ts';
import { take } from '../lib/shape.ts';
import { useLayout } from '../testing/page.tsx';
import { goTo, KEYS, pressKey } from './commands.ts';
import { count, nearest, queryOf } from './find.ts';
import { litLines, speaking, stepping, writable } from './parts.ts';
import { newState } from './setup.ts';
import { committed, marked, sinceCommit } from './since.ts';

let view: EditorView;
const host = { name: 'a.ts on mercy', updated: () => {}, finder: () => {} };
async function open(text: string, { language = 'TypeScript', unit = '  ', device = { touch: false, apple: false }, cursor = 0 } = {}) {
  view?.destroy();
  view = new EditorView({ parent: document.body, state: newState(take(text).doc, { canWrite: true, unit, host, device }) });
  view.dispatch({ effects: speaking(await loadLanguage(language)), selection: { anchor: cursor } });
}
beforeEach(() => { useLayout(); });
afterEach(() => { view.destroy(); vi.restoreAllMocks(); });
const text = () => view.state.doc.toString();
const key = (name: string, init: KeyboardEventInit = {}) => runScopeHandlers(view, new KeyboardEvent('keydown', { key: name, code: name.length === 1 ? `Key${name.toUpperCase()}` : name, ...init }), 'editor');
const mark = (from: number, to: number) => view.dispatch({ selection: { anchor: from, head: to } });
/** What a keyboard puts in, as the page gets it. */
const put = (sign: string, from = view.state.selection.main.from, to = view.state.selection.main.to) => {
  const plain = () => view.state.update({ changes: { from, to, insert: sign }, selection: { anchor: from + sign.length }, userEvent: 'input.type' });
  if (!view.state.facet(EditorView.inputHandler).some((handler) => handler(view, from, to, sign, plain))) view.dispatch(plain());
};

describe('the keys', () => {
  it('Tab goes to the next stop, or moves what is marked; Shift Tab goes back', async () => {
    await open('if (a) {\nb;\n}', { cursor: 9 });
    key('Tab');
    expect(text()).toBe('if (a) {\n  b;\n}');
    view.dispatch({ selection: { anchor: 12 } });
    key('Tab');
    expect(text()).toBe('if (a) {\n  b ;\n}');                          // one sign up to the next stop
    mark(0, text().length);
    key('Tab');
    expect(text()).toBe('  if (a) {\n    b ;\n  }');
    key('Tab', { shiftKey: true });
    expect(text()).toBe('if (a) {\n  b ;\n}');
    await open('x', { unit: '\t', cursor: 1 });
    key('Tab');
    expect(text()).toBe('x\t');
    view.dispatch({ effects: stepping('    ') });
    expect(view.state.facet(indentUnit)).toBe('    ');
  });

  it('Enter keeps the step, comments go on and off, lines move and are copied', async () => {
    await open('function a() {', { cursor: 14 });
    key('Enter');
    expect(text()).toBe('function a() {\n  ');
    await open('one\ntwo\n', { cursor: 0 });
    key('/', { ctrlKey: true, code: 'Slash' });
    expect(text()).toBe('// one\ntwo\n');
    key('/', { ctrlKey: true, code: 'Slash' });
    key('ArrowDown', { altKey: true });
    expect(text()).toBe('two\none\n');
    key('ArrowUp', { altKey: true, shiftKey: true });
    expect(text()).toBe('two\none\none\n');
    await open('a = 1', { language: 'Python' });
    key('/', { ctrlKey: true, code: 'Slash' });
    expect(text()).toBe('# a = 1');
  });

  it('Enter inside a bracket goes one step in from the line that opened it, never under the bracket', async () => {
    const enter = async (before: string, after: string, language = 'TypeScript') => {
      await open(before + after, { language, cursor: before.length });
      key('Enter');
      return text();
    };
    expect(await enter('  const found = frames({ size: [640, 480', '] });')).toBe('  const found = frames({ size: [640, 480\n  ] });');
    expect(await enter('  run(first,', ' second);')).toBe('  run(first,\n    second);');
    expect(await enter('  run(first, second', ');')).toBe('  run(first, second\n  );');
    expect(await enter('print(first,', ' second)', 'Python')).toBe('print(first,\n  second)');
    expect(await enter('function a() {', '}')).toBe('function a() {\n  \n}');              // nothing follows the bracket: the language knows best
    expect(await enter('run(a, b);', '')).toBe('run(a, b);\n');
    expect(await enter('if (a) {\n  b();', '\n}')).toBe('if (a) {\n  b();\n  \n}');
  });

  it('Enter in a text over several lines, in a tag or in lines that he has set himself changes nothing of their order', async () => {
    const step = async (before: string, after: string, language = 'TypeScript') => {
      await open(before + after, { language, cursor: before.length });
      key('Enter');
      return text().slice(before.length, text().length - after.length);
    };
    expect(await step('await db.query(`\n      SELECT *\n        FROM a', '\n`);')).toBe('\n        ');       // a blank more would be another text
    expect(await step('cursor.execute("""\n      SELECT *', '\n""")', 'Python')).toBe('\n      ');
    expect(await step('run(a, /* why\n       it is so', '\n*/ b);')).toBe('\n       ');
    expect(await step('run(`a`, `b`,', 'c);')).toBe('\n  ');                                                 // both have ended before here
    expect(await step('run(`${ first(a,', 'b) }`);')).toBe('\n  ');
    expect(await step('  return (<div>\n    <ul>\n      <li>', 'one</li>\n   </ul>\n  </div>);', 'TSX')).toBe('\n        ');
    expect(await step('def f(a,\n      b,', 'c):', 'Python')).toBe('\n      ');                              // his lines stand under the bracket, so the next one does too
    expect(await step('run(a,\n    other(b,\n      c),', 'd);')).toBe('\n    ');
    expect(await step('switch (a) { // why\n  case 1:', '\n}')).toBe('\n    ');
    await open('run(`{\n    "a": 1\n    `);', { cursor: 20 });
    put('}');
    expect(text()).toBe('run(`{\n    "a": 1\n  }  `);');                                                      // a closing bracket in a text stays where he writes it
  });

  it('several cursors on a computer: the same word again, and one line further', async () => {
    await open('let one = one + one;', { cursor: 5 });
    for (let i = 0; i < 3; i += 1) key('d', { ctrlKey: true });
    expect(view.state.selection.ranges).toHaveLength(3);
    view.dispatch(view.state.replaceSelection('two'));
    expect(text()).toBe('let two = two + two;');
  });

  it('undo and redo, back to the opening', async () => {
    await open('');
    for (const sign of 'abc') { put(sign); view.dispatch({}); }
    for (let i = 0; i < 4; i += 1) key('z', { ctrlKey: true });
    expect(text()).toBe('');
    key('y', { ctrlKey: true });
    expect(text()).toBe('abc');
  });
});

describe('a phone', () => {
  it('has a row of signs that writes what stands on it; a bracket brings its other half and is not written twice', async () => {
    await open('');
    for (const id of ['{', '(', '"', '"', ')', '}', ';']) pressKey(view, id);
    expect(text()).toBe('{("")};');
    pressKey(view, 'undo');
    pressKey(view, 'redo');
    expect(text()).toBe('{("")};');
    pressKey(view, 'home');
    pressKey(view, 'tab');
    expect(text()).toBe('  {("")};');
    expect(KEYS.slice(0, 8).map(({ label }) => label)).toEqual(['tab', '{', '}', '(', ')', '[', ']', '=']);
    expect(new Set(KEYS.map(({ id }) => id)).size).toBe(KEYS.length);
    await open('');
    for (const { id, label } of KEYS.filter((one) => !one.name)) { view.dispatch({ changes: { from: 0, to: view.state.doc.length } }); pressKey(view, id); expect(text().startsWith(label)).toBe(true); }
  });

  it('an iPhone\'s typographic signs become plain ones; elsewhere, and in a paste, they stay', async () => {
    await open('', { device: { touch: true, apple: true } });
    put('“');
    expect(text()).toBe('""');
    put('a');
    put('”');
    expect([text(), view.state.selection.main.head]).toEqual(['"a"', 3]);
    await open('-', { device: { touch: true, apple: true }, cursor: 1 });
    put('—', 0, 1);                                                          // the second dash makes one long one of both
    expect(text()).toBe('--');
    view.dispatch(view.state.replaceSelection('“paste”'));
    expect(text()).toBe('--“paste”');
    await open('', { device: { touch: true, apple: false } });
    put('„');
    expect(text()).toBe('„');
  });

  it('marks with the system\'s own hands, a computer with several cursors', async () => {
    await open('abc', { device: { touch: true, apple: false } });
    expect(document.querySelector('.cm-selectionLayer')).toBeNull();
    view.dispatch({ selection: EditorSelection.create([EditorSelection.cursor(0), EditorSelection.cursor(1)]) });
    expect(view.state.selection.ranges).toHaveLength(1);
    await open('abc', { device: { touch: true, apple: true } });
    expect(document.querySelector('.cm-selectionLayer')).not.toBeNull();
    expect(['autocapitalize', 'autocorrect', 'spellcheck'].map((name) => view.contentDOM.getAttribute(name))).toEqual(['off', 'off', 'false']);
  });
});

describe('find', () => {
  const wanted = (search: string, more = {}) => queryOf({ search, replace: '', caseSensitive: false, wholeWord: false, regexp: false, ...more });
  it('counts, goes on and round, and takes what he types as text', async () => {
    await open('One one\none.two \\n a+');
    expect(count(view.state, wanted('one'))).toEqual({ all: 3, now: 0, more: false });
    expect([count(view.state, wanted('one', { caseSensitive: true })).all, count(view.state, wanted('on', { wholeWord: true })).all, count(view.state, wanted('o.e', { regexp: true })).all]).toEqual([2, 0, 3]);
    expect([count(view.state, wanted('\\n')).all, count(view.state, wanted('a+')).all]).toEqual([1, 1]);
    expect([wanted('(', { regexp: true }).valid, count(view.state, wanted('(', { regexp: true })).all, count(view.state, wanted('x*', { regexp: true })).all]).toEqual([false, 0, 0]);
    openSearchPanel(view);
    view.dispatch({ effects: setSearchQuery.of(wanted('one')) });
    nearest(view, wanted('one'));
    expect(count(view.state, wanted('one')).now).toBe(1);
    findNext(view); findNext(view); findNext(view);
    expect(count(view.state, wanted('one')).now).toBe(1);
  });

  it('replaces one or all, with the parts of an expression', async () => {
    await open('a1 a2 a3');
    openSearchPanel(view);
    view.dispatch({ effects: setSearchQuery.of(wanted('a(\\d)', { regexp: true, replace: '$1b' })) });
    const tried = () => vi.waitFor(() => expect(getSearchQuery(view.state).valid).toBe(true));          // an expression is tried first, also after a change (guard.ts)
    await tried();
    nearest(view, wanted('a(\\d)', { regexp: true }));
    replaceNext(view);
    expect(text()).toBe('1b a2 a3');
    await tried();
    replaceAll(view);
    expect(text()).toBe('1b 2b 3b');
  });
});

it('goes to a line and a column, and never beyond the end', async () => {
  await open('one\ntwo three\n');
  goTo(view, { line: 2, col: 4, len: 5 });
  expect(view.state.sliceDoc(view.state.selection.main.from, view.state.selection.main.to)).toBe('three');
  goTo(view, { line: 99, col: 99, len: 5 });
  expect(view.state.selection.main.head).toBe(text().length);
});

it('a file that he may not write takes no key', async () => {
  await open('one');
  view.dispatch({ effects: writable(false) });
  for (const { id } of KEYS) pressKey(view, id);
  key('Tab');
  key('Enter');
  expect(text()).toBe('one');
});

it('marks what is not as in the last commit, after he has stopped typing', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  await open('one\ntwo\nnew\nthree\n');
  view.dispatch({ effects: committed.of(Text.of(['one', 'two', 'gone', 'three', 'last', ''])) });
  expect(marked(view.state)).toBe(0);
  vi.advanceTimersByTime(500);
  expect(marked(view.state)).toBeGreaterThan(0);
  view.dispatch({ effects: committed.of(null) });
  expect(marked(view.state)).toBe(0);
  vi.useRealTimers();
  expect(sinceCommit(Text.of(['a', 'b', 'c', '']), Text.of(['a', 'x', 'c', 'd', '']))).toEqual({ changed: [2, 4], removed: [] });
  expect(sinceCommit(Text.of(['a', 'b', 'c']), Text.of(['a', 'c']))).toEqual({ changed: [], removed: [2] });
  expect(litLines(view.state)).toBe(0);
});

it('a view that shows a text again has its marks at once, not after the pause of typing', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  await open('one\nnew\n');
  view.dispatch({ effects: committed.of(Text.of(['one', ''])) });     // he opens a difference before the pause is over
  const { state } = view;
  view.destroy();
  view = new EditorView({ parent: document.body, state });
  vi.advanceTimersByTime(1);
  expect(marked(view.state)).toBeGreaterThan(0);
  vi.useRealTimers();
});
