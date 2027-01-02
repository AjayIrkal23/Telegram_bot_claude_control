import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { expect, test } from 'vitest';
import { askedText, renderArea, sayYes } from '../testing.tsx';
import type { SettingRow } from '../types/registry.ts';
import { SettingRows } from './SettingRows.tsx';

const click = async (name: string | RegExp, role = 'button') => { const found = await screen.findByRole(role, { name }); await act(async () => { fireEvent.click(found); }); };
const show = (row: SettingRow) => renderArea(<SettingRows panel="privacy" />, { act: (id) => (id === 'settings.list' ? [row] : true) });
const answer = () => document.querySelector('dialog[open]:not([data-closing]) [data-answer]')!.textContent;

test.each([
  [{ id: 'lock', label: 'Lock the screen', kind: 'toggle', value: false, tap: true }, 'Turn on Lock the screen on mercy?', 'Turn on'],
  [{ id: 'lock', label: 'Lock the screen', kind: 'toggle', value: true, tap: true }, 'Turn off Lock the screen on mercy?', 'Turn off'],
  [{ id: 'history.clear', label: 'Clear the recent files', kind: 'action', value: null, tap: true }, 'Clear the recent files on mercy?', 'Clear'],
] as [SettingRow, string, string][])('a switch and a deed ask in their own words: %s', async (row, title, button) => {
  show(row);
  if (row.kind === 'toggle') await click(row.label, 'switch'); else await click('Clear');
  expect(await askedText()).toContain(title);
  expect(answer()).toBe(button);
});

test('a choice asks with what was picked, and its button is "Change it"', async () => {
  const { link } = show({ id: 'age', label: 'Delete them after', kind: 'choice', value: 7, tap: true, options: [{ v: 7, label: '7 days' }, { v: 30, label: '30 days' }] });
  await click(/^Delete them after/);
  await click('30 days', 'radio');
  expect(await askedText()).toContain('Delete them after on mercy: 30 days?');
  expect(answer()).toBe('Change it');
  await sayYes();
  await waitFor(() => expect(link.ran.at(-1)).toMatchObject({ id: 'settings.set', args: { id: 'age', value: '30' } }));
});

test('"Reset to the default" asks with a button that says Reset', async () => {
  show({ id: 'a.motion', label: 'Animations', kind: 'toggle', value: true });
  await click('More for Animations');
  await click('Reset to the default');
  expect(await askedText()).toContain('Reset Animations on mercy to the default?');
  expect(answer()).toBe('Reset');
});

test('a row for a number says what it takes, and offers Save only for a number that fits', async () => {
  const { link } = show({ id: 'ws.count', label: 'Number of workspaces', kind: 'number', value: 4, min: 1, max: 36, hint: 'From the next sign-in.' });
  const field = await screen.findByRole('textbox', { name: 'Number of workspaces' });
  expect(screen.getByText('1 to 36. From the next sign-in.')).toBeTruthy();
  for (const text of ['0', '37', 'many', '']) {
    fireEvent.change(field, { target: { value: text } });
    expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Save' }).disabled, text).toBe(true);
    await act(async () => { fireEvent.submit(field.closest('form')!); });
  }
  expect(link.ran.filter(({ id }) => id === 'settings.set')).toEqual([]);
  fireEvent.change(field, { target: { value: '36' } });
  await click('Save');
  await waitFor(() => expect(link.ran.at(-1)).toMatchObject({ id: 'settings.set', args: { value: '36' } }));
});

test('a number whose PC names no limits says none and takes any number', async () => {
  show({ id: 'night.from', label: 'Night light from', kind: 'number', value: 20 });
  const field = await screen.findByRole('textbox', { name: 'Night light from' });
  expect(screen.queryByText(/ to /)).toBeNull();
  fireEvent.change(field, { target: { value: '21.5' } });
  expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Save' }).disabled).toBe(false);
});

test('a list to which nothing is left to add has no "Add"', async () => {
  const options = [{ v: 'eyesight', label: 'Rest the eyes' }, { v: 'movement', label: 'Move about' }];
  show({ id: 'breaks.selected', label: 'Break reminders', kind: 'list', value: ['eyesight', 'movement'], options });
  await click(/^Break reminders/);
  expect(screen.queryByRole('heading', { name: 'Add' })).toBeNull();
  await click('Remove Move about');
  expect(screen.getByRole('heading', { name: 'Add' })).toBeTruthy();
});
