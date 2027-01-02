import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { RowValue } from '../search/RowValue.tsx';
import { renderArea } from '../testing.tsx';
import type { SettingRow } from '../types/registry.ts';
import { SettingRows } from './SettingRows.tsx';

let mode = 'balanced';
let name = 'desk';
let broken = false;
const rows = (): SettingRow[] => [{ id: 'mode', label: 'Power mode', kind: 'info', value: mode }, { id: 'name', label: 'Name', kind: 'text', value: name }];
const answer = (id: string) => {
  if (broken) throw new VpcError('failed', 'gsettings did not answer');
  return id === 'settings.list' ? rows() : true;
};
const marked = (rev: string) => ({ displays: { settings_rev: rev } });
const reads = (link: { ran: { id: string }[] }) => link.ran.filter(({ id }) => id === 'settings.list').length;
const look = async (state: 'hidden' | 'visible') => {
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue(state);
  await act(async () => { document.dispatchEvent(new Event('visibilitychange')); });
};

afterEach(async () => { await look('visible'); vi.restoreAllMocks(); mode = 'balanced'; name = 'desk'; broken = false; });

test('a change at the PC shows on the open page, once, and what he types there stays', async () => {
  const { link } = renderArea(<SettingRows panel="power" />, { act: answer, topics: marked('a') });
  await screen.findByText('balanced');
  fireEvent.change(screen.getByRole('textbox', { name: 'Name' }), { target: { value: 'half a na' } });
  await act(async () => link.tell('displays', { settings_rev: 'a', night: true }));       // something else moved
  expect(reads(link)).toBe(1);
  [mode, name] = ['performance', 'other'];
  for (const rev of ['b', 'c', 'd']) await act(async () => link.tell('displays', { settings_rev: rev }));       // a burst of marks
  expect(await screen.findByText('performance')).toBeTruthy();
  await act(() => new Promise((done) => { setTimeout(done, 250); }));
  expect(reads(link)).toBe(2);
  expect(screen.getByRole<HTMLInputElement>('textbox', { name: 'Name' }).value).toBe('half a na');
});

test('coming back to the app reads the rows again; when that fails the old ones stay', async () => {
  const { link } = renderArea(<SettingRows panel="power" />, { act: answer });
  await screen.findByText('balanced');
  mode = 'saver';
  await look('hidden');
  expect(reads(link)).toBe(1);
  await look('visible');
  expect(await screen.findByText('saver')).toBeTruthy();
  broken = true;
  await look('hidden');
  await look('visible');
  await waitFor(() => expect(reads(link)).toBe(3));
  expect(screen.getByText('saver')).toBeTruthy();
  expect(screen.queryByText('gsettings did not answer')).toBeNull();
});

test('a value beside a search result follows as well, one reading for all results of a panel', async () => {
  const { link } = renderArea(<><RowValue panel="power" id="mode" /><RowValue panel="power" id="name" /></>, { act: answer, topics: marked('a') });
  const topic = vi.spyOn(link, 'topic');
  await screen.findByText('balanced');
  mode = 'saver';
  await look('hidden');
  await look('visible');
  expect(await screen.findByText('saver')).toBeTruthy();
  expect(reads(link)).toBe(2);
  expect(topic).not.toHaveBeenCalledWith('displays', { panel: 'power' });        // not yet: he may still be typing
  await waitFor(() => expect(topic).toHaveBeenCalledWith('displays', { panel: 'power' }), { timeout: 2000 });
  mode = 'performance';
  await act(async () => link.tell('displays', { settings_rev: 'b' }));
  expect(await screen.findByText('performance')).toBeTruthy();
  expect(reads(link)).toBe(3);
});

test('an open list follows the PC while it is untouched, and a begun change starts again when the PC changes the list', async () => {
  let held = ['firefox', 'files'];
  const list = (id: string) => (id === 'settings.list' ? [{ id: 'dock.favorites', label: 'Pinned apps', kind: 'list', value: held }] : true);
  const { link } = renderArea(<SettingRows panel="dock" />, { topics: marked('a'), act: list });
  const press = async (name: string | RegExp) => { const button = await screen.findByRole('button', { name }); await act(async () => { fireEvent.click(button); }); };
  const changedAtThePc = async (rev: string, next: string[]) => {
    held = next;
    await act(async () => link.tell('displays', { settings_rev: rev }));
    await act(() => new Promise((done) => { setTimeout(done, 300); }));      // a mark is read after 200 ms
  };
  const save = () => screen.getByRole<HTMLButtonElement>('button', { name: 'Save' });
  await press(/^Pinned apps/);
  await changedAtThePc('b', ['firefox', 'files', 'pinned-at-the-pc']);
  expect(screen.getByText('pinned-at-the-pc')).toBeTruthy();
  expect(save().disabled).toBe(true);               // nothing of his to write over it
  await press('Remove firefox');
  expect(save().disabled).toBe(false);
  await changedAtThePc('c', ['files', 'terminal']);
  expect(screen.queryByText('pinned-at-the-pc')).toBeNull();
  expect(screen.getByRole('button', { name: 'Remove terminal' })).toBeTruthy();
  expect(save().disabled).toBe(true);
});
