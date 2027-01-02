import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { expect, test } from 'vitest';
import { renderArea } from '../testing.tsx';
import type { SettingRow } from '../types/registry.ts';
import { SettingRows } from './SettingRows.tsx';

const click = async (name: string | RegExp) => { const button = await screen.findByRole('button', { name }); await act(async () => { fireEvent.click(button); }); };
const show = (row: SettingRow) => renderArea(<SettingRows panel="power" />, { act: (id) => (id === 'settings.list' ? [row] : true) });
const written = (link: { ran: { id: string; args: any }[] }) => link.ran.filter(({ id }) => id === 'settings.set').map(({ args }) => args.value);
const minutes: SettingRow = { id: 'idle', label: 'Blank the screen after', kind: 'number', value: 10, min: 1, max: 60, unit: 'min' };

test.each(['', '  ', 'soon', '1e999', '3 min', '0', '61'])('what is no number, or lies outside, is not offered to be saved: %j', async (text) => {
  const { link } = show(minutes);
  const field = await screen.findByRole('textbox', { name: 'Blank the screen after' });
  fireEvent.change(field, { target: { value: text } });
  expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Save' }).disabled).toBe(true);
  await act(async () => { fireEvent.submit(field.closest('form')!); });          // the Enter key
  expect(written(link)).toEqual([]);
  expect((field as HTMLInputElement).value).toBe(text);          // what he typed stays, to be corrected
});

test('a comma is a point, and the space around a number is none of it', async () => {
  const { link } = show(minutes);
  fireEvent.change(await screen.findByRole('textbox', { name: 'Blank the screen after' }), { target: { value: ' 2,5 ' } });
  await click('Save');
  await waitFor(() => expect(written(link)).toEqual(['2.5']));
});

test('a long list of what may be added says how much more there is', async () => {
  const options = Array.from({ length: 73 }, (_, i) => ({ v: `z${i}`, label: `Zone ${i}` }));
  show({ id: 'zones', label: 'Clocks', kind: 'list', value: [], options });
  await click(/^Clocks/);
  expect(screen.getAllByRole('button', { name: /^Zone/ })).toHaveLength(50);
  expect(screen.getByText('23 more. Type in Find to see them.')).toBeTruthy();
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'zone 7' } });
  expect(screen.queryByText(/more\. Type/)).toBeNull();
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'berlin' } });
  expect(screen.getByText('Nothing called "berlin".')).toBeTruthy();
});

test('Save also takes the line that still stands in the field', async () => {
  const { link } = show({ id: 'hosts', label: 'No proxy for', kind: 'list', value: ['localhost'] });
  await click(/^No proxy for/);
  fireEvent.change(screen.getByRole('textbox', { name: 'Add to No proxy for' }), { target: { value: ' 10.0.0.1 ' } });
  await click('Save');
  await waitFor(() => expect(written(link)).toEqual(['["localhost","10.0.0.1"]']));
});
