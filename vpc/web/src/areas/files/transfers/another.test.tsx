import { act as settle, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { pickedFiles } from './lib/tree.ts';
import { answer, send } from './queue/control.ts';
import { queue } from './queue/store.ts';
import { file } from './testing/disk.ts';
import { emptyQueue, openApp, sheet } from './testing/page.tsx';

beforeEach(() => { vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 390); });
afterEach(async () => { await emptyQueue(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const press = async (name: string) => settle(async () => { fireEvent.click(sheet().getByRole('button', { name })); });
const item = () => queue.get().items[0];

/** report.pdf goes over the one that is there, on his word, and the browser has lost it: "Choose" is offered. */
async function lost() {
  const { mercy } = await openApp(['mercy', 'files', 'transfers']);
  for (const name of ['report.pdf', 'holiday.jpg']) mercy.files.set(`/d/${name}`, new Uint8Array([1]));
  const first = file('report.pdf', 5000);
  await settle(async () => { send(pickedFiles([first]), { pc: 'mercy', dir: { path: '/d' } }); });
  await waitFor(() => expect(item().state).toBe('taken'));
  const unreadable = () => Promise.reject(new DOMException('gone', 'NotReadableError'));
  Object.assign(first, { arrayBuffer: unreadable, slice: () => ({ arrayBuffer: unreadable }) });
  await settle(async () => answer(item().id, 'replace', false));
  await waitFor(() => expect(item().state).toBe('failed'));
  const field = await screen.findByLabelText('report.pdf again');
  const choose = (name: string, size: number) => settle(async () => { fireEvent.change(field, { target: { files: [file(name, size)] } }); });
  const there = () => mercy.files.get('/d/report.pdf')!.length;
  const all = () => Object.fromEntries([...mercy.files].map(([path, bytes]) => [path, bytes.length]));
  return { choose, there, all };
}

it('sends another file than the lost one under its own name, and asks when that name is there already', async () => {
  const { choose, all } = await lost();
  await choose('holiday.jpg', 777);
  expect(await screen.findByText('That is another file')).toBeTruthy();
  expect(screen.getByRole('dialog').textContent).toContain('holiday.jpg is not report.pdf. It goes to d on mercy under its own name.');
  await press('Cancel');
  expect(queue.get().items).toHaveLength(1);
  await choose('holiday.jpg', 777);                              // the same one again, after "Cancel"
  await press('Send it');
  // "Replace" was his word for report.pdf alone.
  expect(await screen.findByText('There is something with that name')).toBeTruthy();
  expect(queue.get().items.map(({ name, state, replace }) => [name, state, replace])).toEqual([['report.pdf', 'failed', true], ['holiday.jpg', 'taken', false]]);
  expect(all()).toEqual({ '/d/report.pdf': 1, '/d/holiday.jpg': 1 });
  await settle(async () => { fireEvent.click(screen.getByRole('button', { name: 'Keep both' })); });
  await waitFor(() => expect(all()).toEqual({ '/d/report.pdf': 1, '/d/holiday.jpg': 1, '/d/holiday (2).jpg': 777 }));
  expect(item()).toMatchObject({ name: 'report.pdf', state: 'failed' });          // it can still be chosen
}, 30_000);

it('asks nothing when the name is the same, also when the file was changed since', async () => {
  const { choose, there } = await lost();
  await choose('report.pdf', 6000);
  await waitFor(() => expect(there()).toBe(6000));
  expect(screen.queryByRole('dialog')?.textContent).toBeUndefined();
}, 30_000);
