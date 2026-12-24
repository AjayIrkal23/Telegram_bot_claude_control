// @vitest-environment jsdom
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { AT, FakeDisk, FakeDrafts } from '../testing/disk.ts';
import { closeDesks, Desk, deskOf, forgetDesk } from './desk.ts';
import type { OpenFile } from './file.ts';
import { compare, endCompare, heard, look, save } from './versions.ts';

/** Answers that come late, twice or in another order. */
let disk: FakeDisk;
let desk: Desk;
let file: OpenFile;
beforeEach(async () => {
  localStorage.clear();
  closeDesks((pc) => new Desk(pc, new FakeDrafts()), ['mercy']);
  desk = deskOf('mercy');
  disk = new FakeDisk({ [AT]: 'one\n' });
  desk.calls = disk;
  await desk.arrive(AT);
  file = desk.find(AT)!;
});
afterEach(() => closeDesks());

const typed = (insert: string) => desk.updated(file, { state: file.state.update({ changes: { from: 0, insert }, userEvent: 'input.type' }).state, docChanged: true, selectionSet: true } as never);
const text = () => file.state.doc.toString();
/** As long as it takes: a busy PC is no fault. */
vi.setConfig({ testTimeout: 40_000 });
const settled = () => vi.waitFor(() => expect(file.looking).toBeNull(), 15_000);

test('a stale row of the topic changes nothing, neither his saved text nor what he has typed since', async () => {
  const old = await disk.rows([AT]);
  typed('mine\n');
  await save(desk, file);
  heard(desk, old);
  await settled();
  expect([file.trouble, text(), file.dirty]).toEqual([null, 'mine\none\n', false]);
  typed('more\n');
  heard(desk, old);
  await settled();
  expect([file.trouble, text(), file.dirty]).toEqual([null, 'more\nmine\none\n', true]);
});

test('a text that was read before he saved, and arrives after it, is the older one', async () => {
  let arrives = () => {};
  disk.slow = new Promise<void>((done) => { arrives = done; });
  const looks = look(desk, file);
  await vi.waitFor(() => expect(disk.slow).toBeNull(), 15_000);
  typed('mine\n');
  expect(await save(desk, file)).toBe(true);
  arrives();
  await looks;
  expect([text(), file.trouble, file.dirty]).toEqual(['mine\none\n', null, false]);
  typed('more\n');
  expect(await save(desk, file)).toBe(true);
  expect(disk.text()).toBe('more\nmine\none\n');
});

test.each([
  ['finds the old version again', () => { disk.write(AT, 'one\n'); }], ['gets no answer', () => { disk.away = true; }],
])('the PC has refused, and the page %s when it looks why: it says that nothing is saved, and the next Save goes through', async (_, then) => {
  typed('mine\n');
  disk.before = () => { disk.write(AT, 'by Claude\n'); };
  desk.calls = { save: disk.save.bind(disk), open: async (path) => { then(); return disk.open(path); } };
  expect(await save(desk, file)).toBe(false);
  expect([file.wrong, text(), file.dirty]).toEqual(['Not saved: it was just being changed on mercy. Save again.', 'mine\none\n', true]);
  disk.away = false;
  disk.write(AT, 'one\n');
  expect(await save(desk, file)).toBe(true);
  expect([file.wrong, disk.text()]).toEqual(['', 'mine\none\n']);
});

test('he saves over the version that stood beside his text when he said so', async () => {
  typed('mine\n');
  disk.write(AT, 'by Claude\n');
  await look(desk, file);
  compare(desk, file);
  const saving = save(desk, file);
  endCompare(desk, file);
  expect(await saving).toBe(true);
  expect([disk.text(), file.trouble]).toEqual(['mine\none\n', null]);
});

test('taken off the list of the PC: not even the names of his files stay, whatever the page still does while it closes', async () => {
  desk.write();
  expect(localStorage.getItem('vpc-code:mercy')).toContain('app.ts');
  forgetDesk('mercy');
  desk.write();
  window.dispatchEvent(new Event('pagehide'));
  expect(localStorage.getItem('vpc-code:mercy')).toBeNull();
  expect(deskOf('mercy').files).toEqual([]);
});
