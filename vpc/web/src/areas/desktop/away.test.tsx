import { act, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { bars, Late } from '../overview/testing/late.tsx';
import { AppsPage } from './AppsPage.tsx';
import { ClipboardPage } from './ClipboardPage.tsx';
import { DisplaysPage } from './DisplaysPage.tsx';
import { answers, APPS, DISPLAYS, GUARD, WINDOWS } from './fixtures.ts';
import { GuardPage } from './GuardPage.tsx';
import { KeyboardPage } from './KeyboardPage.tsx';
import { NotificationsPage } from './NotificationsPage.tsx';
import { rowsPage } from './rowPages.tsx';
import { WindowsPage } from './WindowsPage.tsx';

const SENTENCE = /^mercy does not answer/;
const topics = { apps: APPS, windows: WINDOWS, displays: DISPLAYS, guard: GUARD };

describe('a desktop page of a PC that does not answer', () => {
  it.each([
    ['Apps', AppsPage], ['Windows', WindowsPage], ['Clipboard', ClipboardPage], ['Displays', DisplaysPage], ['Face Guard', GuardPage],
    ['Keyboard', KeyboardPage], ['Notifications', NotificationsPage], ['Dock', rowsPage('Dock', 'dock')],
  ] as const)('%s says so, and stops saying it when the PC is back', async (_, Page) => {
    const view = renderArea(<Page />, { act: answers(), topics });
    await act(async () => {});                                       // what it asks for comes first: only then there are old values
    await act(async () => view.link.set({ state: 'offline' }));
    expect(screen.getByText(SENTENCE)).toBeTruthy();
    await act(async () => view.link.set({ state: 'ready' }));
    expect(screen.queryByText(SENTENCE)).toBeNull();
  });

  it.each([['Apps', AppsPage], ['Windows', WindowsPage], ['Displays', DisplaysPage], ['Face Guard', GuardPage]] as const)(
    '%s, which it never read, draws no bars and speaks of no old values', async (_, Page) => {
      const view = renderArea(<Page />, { act: answers() });
      await act(async () => view.link.set({ state: 'offline' }));
      expect(screen.getAllByText(/answer/).map((one) => one.textContent)).toEqual(['mercy does not answer.']);
      expect(await bars()).toEqual([]);
      expect(screen.getByRole('button', { name: 'Try now' })).toBeTruthy();
    });

  it.each([
    ['Clipboard', ClipboardPage], ['Keyboard', KeyboardPage], ['Notifications', NotificationsPage], ['Displays', DisplaysPage], ['Apps', AppsPage],
    ['Dock', rowsPage('Dock', 'dock')],
  ] as const)('%s, opened while the PC is away, waits for no rows, and reads them when it is back', async (_, Page) => {
    const view = renderArea(<Late><Page /></Late>, { act: answers() });
    await act(async () => view.link.set({ state: 'offline' }));
    expect(screen.getAllByText(/answer/).map((one) => one.textContent)).toEqual(['mercy does not answer.']);
    expect(await bars()).toEqual([]);
    await act(async () => view.link.set({ state: 'ready' }));
    expect(screen.queryByText('mercy does not answer.')).toBeNull();
    expect(view.link.ran.some(({ id }) => id === 'settings.list')).toBe(Page !== ClipboardPage);
  });
});
