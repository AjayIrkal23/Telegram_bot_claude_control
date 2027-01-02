import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test } from 'vitest';
import { shortcuts } from '../shell/useKeys.ts';
import { getConfig, startApp } from '../state/app.ts';
import { replace } from '../state/nav.ts';
import { renderApp, typePin } from '../testing.tsx';
import type { SystemWords } from '../types/system.ts';

const APP = ['mercy', 'settings', 'app'];
const click = (name: string | RegExp) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const title = () => [...document.querySelectorAll('dialog[open]:not([data-closing]) h2')].map((one) => one.textContent);

afterEach(() => replace([]));

test('a PC without a PIN gets its first one, and is not asked for a second one after it', async () => {
  const { link } = renderApp(APP, { unlocked: false });
  await act(async () => { link.set({ pinSet: false }); });
  expect(screen.queryByRole('button', { name: 'Change the PIN' })).toBeNull();
  await click('Set a PIN');
  expect(title()).toEqual(['mercy has no PIN yet. Set one now.']);
  await typePin('975310');
  await typePin('975310');
  await waitFor(() => expect(link.get().unlocked).toBe(true));
  await waitFor(() => expect(title()).toEqual([]));
});

test('a locked PC is unlocked first: nobody types a new PIN twice to hear only then that the old one is wrong', async () => {
  renderApp(APP, { unlocked: false });
  await click('Change the PIN');
  expect(title()).toEqual(['Unlock mercy']);
  await typePin();
  await waitFor(() => expect(title()).toEqual(['Change the PIN']));
});

test('while the PC does not answer its PIN cannot be changed nor its door closed, and nothing is asked', async () => {
  const { link } = renderApp(APP);
  expect(screen.getByRole('button', { name: /^Turn off Docketrun Assist/ })).toBeTruthy();
  await act(async () => { link.set({ state: 'offline' }); });
  expect(screen.queryByRole('button', { name: 'Change the PIN' })).toBeNull();
  expect(screen.getByText('mercy does not answer.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: /^Turn off Docketrun Assist/ })).toBeNull();
  expect(screen.getByText('mercy does not answer: its door cannot be closed from here.')).toBeTruthy();
});

test('with one PC the keyboard list of the settings names no second one', () => {
  const { link } = renderApp(APP);
  const keys = () => shortcuts({ terminal: 'Terminal' } as SystemWords).map(([key]) => key);
  expect(keys()).toContain('1, 2');
  startApp(getConfig(), [link], []);
  expect(keys()).not.toContain('1, 2');
});

test('Lock everything says what goes on running in the words of each system', async () => {
  const first = renderApp(APP);
  expect(screen.getByText('On mercy and girni. Programs and terminals go on running.')).toBeTruthy();
  first.unmount();
  renderApp(APP, { system: 'windows' });
  expect(screen.getByText('On mercy and girni. Programs, terminals and PowerShell go on running.')).toBeTruthy();
});
