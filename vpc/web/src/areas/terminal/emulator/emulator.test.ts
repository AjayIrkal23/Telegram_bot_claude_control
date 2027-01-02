import { Terminal, type ILink } from '@xterm/xterm';
import { afterEach, beforeAll, expect, it, vi } from 'vitest';
import type { Emulator } from '../types/term.ts';
import { createEmulator } from './emulator.ts';

/** How many terminals the graphics card draws; jsdom has none, so a stand-in counts. */
const card = vi.hoisted(() => ({ draws: 0 }));
vi.mock('@xterm/addon-webgl', () => ({ WebglAddon: class { onContextLoss() {} activate() { card.draws += 1; } dispose() { card.draws -= 1; } } }));

beforeAll(() => {
  Object.defineProperty(document, 'fonts', { value: { load: async () => [] }, configurable: true });
  // jsdom draws nothing; xterm.js only has to get numbers for the width of a letter.
  const paper = { font: '', measureText: () => ({ width: 8, fontBoundingBoxAscent: 10, fontBoundingBoxDescent: 3, actualBoundingBoxAscent: 8, actualBoundingBoxDescent: 2 }) };
  HTMLCanvasElement.prototype.getContext = (() => paper) as never;
});

let open: Emulator | undefined;
afterEach(() => { open?.dispose(); open = undefined; document.body.replaceChildren(); });

/** What the page would send to the shell after the terminal has shown `shown`. */
async function typedBy(shown: string, sent: string[] = []): Promise<string> {
  const host = document.body.appendChild(document.createElement('div'));
  const data = vi.fn((bytes: Uint8Array) => { sent.push(new TextDecoder().decode(bytes)); });
  open = await createEmulator({ host, font: 14, touch: true, windows: false, full: () => false,
    on: { data, size() {}, back() {}, tap() {}, hold() {}, pinch() {}, link() {}, path() {}, copied() {}, pasted() {}, own: () => false } });
  await new Promise<void>((done) => open!.write(new TextEncoder().encode(shown), done));
  return sent.join('');
}

// A file of a stranger, shown with cat, can put each of these; the answer of the terminal would be typed into the shell.
it.each([
  ['which terminal', '\x1b[c'],
  ['which version of it', '\x1b[>c'],
  ['whether it works', '\x1b[5n'],
  ['where the cursor is', '\x1b[6n'],
  ['where the cursor is, the DEC way', '\x1b[?6n'],
  ['a mode', '\x1b[4$p'],
  ['a mode of its own', '\x1b[?2004$p'],
  ['its name', '\x1b[>q'],
  ['its keys', '\x1b[?u'],
  ['a setting', '\x1bP$qm\x1b\\'],
  ['one of the sixteen colours', '\x1b]4;1;?\x07'],
  ['the colour of the text', '\x1b]10;?\x07'],
  ['the colour of the ground', '\x1b]11;?\x07'],
  ['the colour of the cursor', '\x1b]12;?\x07'],
])('answers nothing by itself when a program asks %s', async (_, question) => {
  expect(await typedBy(question)).toBe('');
});

it('tells nothing later either, when a program asks to hear of every change of the colours', async () => {
  const sent: string[] = [];
  await typedBy('\x1b[?2031h', sent);
  document.documentElement.dataset.theme = 'light';
  await new Promise((done) => { setTimeout(done, 20); });
  expect(sent.join('')).toBe('');
});

it('takes a path that was broken over two rows as one, with wide letters before the break', async () => {
  const providers = vi.spyOn(Terminal.prototype, 'registerLinkProvider');
  const opened: unknown[] = [];
  const host = document.body.appendChild(document.createElement('div'));
  open = await createEmulator({ host, font: 14, touch: true, windows: false, full: () => false,
    on: { data() {}, size() {}, back() {}, tap() {}, hold() {}, pinch() {}, link() {}, path: (link) => opened.push([link.path, link.line]), copied() {}, pasted() {}, own: () => false } });
  // 80 columns: the path begins in the first row, where one cell is left over: a letter two cells wide goes to the next row.
  const path = `src/${'a'.repeat(71)}日本語/app.ts`;
  await new Promise<void>((done) => open!.write(new TextEncoder().encode(`see ${path}:42 ok`), done));
  const links = await Promise.all([1, 2].map((row) => new Promise<ILink[]>((give) => providers.mock.calls.at(-1)![0].provideLinks(row, (found) => give(found ?? [])))));
  expect(links.map((row) => row.map(({ text }) => text))).toEqual([[`${path}:42`], [`${path}:42`]]);
  expect([links[1][0].range.start.y, links[1][0].range.end.y]).toEqual([1, 2]);
  links[1][0].activate(new MouseEvent('click'), links[1][0].text);
  expect(opened).toEqual([[path, 42]]);
  providers.mockRestore();
});

// Without it a long output is slow. It draws faint text at half strength, 3:1 on a light ground: a known limit, xterm.js has no setting for it.
it('keeps the graphics card of a computer drawing in both colour sets', async () => {
  const colours = async (theme: string) => { document.documentElement.dataset.theme = theme; await new Promise((done) => { setTimeout(done, 20); }); };
  await colours('light');
  const host = document.body.appendChild(document.createElement('div'));
  open = await createEmulator({ host, font: 14, touch: false, windows: false, full: () => false,
    on: { data() {}, size() {}, back() {}, tap() {}, hold() {}, pinch() {}, link() {}, path() {}, copied() {}, pasted() {}, own: () => false } });
  expect(card.draws).toBe(1);
  await colours('dark');
  await colours('light');
  expect(card.draws).toBe(1);
});

it('still draws what a program says with the same kinds of sequences', async () => {
  expect(await typedBy('\x1b]4;1;#ff0000\x07\x1b]10;#00ff00\x07one\r\ntwo')).toBe('');
  expect(open!.screen()).toBe('one\ntwo');
});
