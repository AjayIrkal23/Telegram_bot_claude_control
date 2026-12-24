import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { currentPath, go } from '../../../core/state/nav.ts';
import { pickedFiles, pickedFolder } from './lib/tree.ts';
import { send } from './queue/control.ts';
import { forgetLost, type Lost } from './queue/lost.ts';
import { file, line } from './testing/disk.ts';
import { emptyQueue, openApp } from './testing/page.tsx';

beforeEach(() => { localStorage.clear(); vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 390); });
afterEach(async () => { await emptyQueue(); await settle(async () => forgetLost()); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const notes = (): Lost[][] => Object.keys(localStorage).filter((key) => key.startsWith('vpc-unsent:')).map((key) => JSON.parse(localStorage.getItem(key)!));
const press = async (name: string, inside: { getByRole: typeof screen.getByRole } = screen) => settle(async () => { fireEvent.click(inside.getByRole('button', { name })); });
/** What a window that is gone has left behind. */
const leave = (more: Partial<Lost>, key = 'gone') => localStorage.setItem(`vpc-unsent:${key}`, JSON.stringify([{ id: `l-${key}`, pc: 'mercy', dir: { path: '/home/mercy/Downloads' }, root: false, n: 28, name: 'IMG_1.jpg', ...more }]));

it('notes what is still to go, how much and where to, and nothing any more when all of it is there', async () => {
  await openApp(['mercy', 'files']);
  let let_go!: () => void;
  line.hold = new Promise((done) => { let_go = done; });
  await settle(async () => { send(pickedFiles([file('a.jpg'), file('b.jpg'), file('c.jpg')]), { pc: 'mercy', dir: { path: '/d' } }); });
  const trip = [file('one.jpg', 10, { way: 'trip/one.jpg' }), file('two.jpg', 20, { way: 'trip/day 1/two.jpg' })];
  await settle(async () => { send(pickedFolder(trip), { pc: 'girni', dir: { path: '/d' } }); });
  await waitFor(() => expect(notes()).toMatchObject([[{ pc: 'mercy', dir: { path: '/d' }, n: 3, name: 'a.jpg' }, { pc: 'girni', dir: { path: '/d' }, n: 2, name: 'trip', folder: true }]]));
  line.hold = null;
  await settle(async () => let_go());
  await waitFor(() => expect(notes()).toEqual([]), { timeout: 3000 });
});

it('says on the next start what did not leave, and sends it to the same folder when he chooses it again', async () => {
  leave({ n: 2, name: 'IMG_1.jpg' });
  const { mercy } = await openApp(['mercy', 'overview']);
  expect(await within(await screen.findByRole('region', { name: 'Transfers' })).findByText('2 files did not come through')).toBeTruthy();
  expect(screen.getByText('The app was closed before')).toBeTruthy();
  await settle(async () => go(['mercy', 'files', 'transfers']));
  const card = within(await screen.findByRole('region', { name: 'Not sent' }));
  expect(card.getByText('IMG_1.jpg and 1 more')).toBeTruthy();
  expect(await card.findByText('to mercy ~/Downloads')).toBeTruthy();
  await settle(async () => { fireEvent.change(card.getByLabelText('IMG_1.jpg for mercy again'), { target: { files: [file('IMG_1.jpg'), file('IMG_2.jpg')] } }); });
  await waitFor(() => expect([...mercy.files.keys()]).toEqual(['/home/mercy/Downloads/IMG_1.jpg', '/home/mercy/Downloads/IMG_2.jpg']));
  expect(screen.queryByRole('region', { name: 'Not sent' })).toBeNull();
});

it('leads back to the files of a copy that had not been handed over, and is gone when he clears the list', async () => {
  leave({ from: 'mercy', pc: 'girni', dir: { path: '/home/mercy/photos' }, n: 12, name: 'a.jpg' });
  leave({}, 'other');
  await openApp(['mercy', 'files', 'transfers']);
  const card = within(await screen.findByRole('region', { name: 'Not sent' }));
  await press('Show', card);
  expect(currentPath()).toEqual(['mercy', 'files', 'at', '/home/mercy/photos']);
  await settle(async () => go(['mercy', 'files', 'transfers']));
  expect(await screen.findByText('IMG_1.jpg and 27 more')).toBeTruthy();
  await press('Clear');
  expect(screen.queryByText('IMG_1.jpg and 27 more')).toBeNull();
  expect(notes()).toEqual([]);
});

it('says nothing about what another window of the app is sending right now, and passes over a broken note', async () => {
  leave({}, 'lives');
  localStorage.setItem('vpc-unsent:broken', '{');
  localStorage.setItem('vpc-unsent:strange', '[{"n":"x"}]');
  vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { locks: { request: () => {}, query: async () => ({ held: [{ name: 'vpc-unsent:lives' }] }) } }));
  await openApp(['mercy', 'files', 'transfers']);
  expect(await screen.findByText('Nothing is on its way')).toBeTruthy();
  expect(localStorage.getItem('vpc-unsent:lives')).not.toBeNull();
  expect(localStorage.getItem('vpc-unsent:broken')).toBeNull();
});
