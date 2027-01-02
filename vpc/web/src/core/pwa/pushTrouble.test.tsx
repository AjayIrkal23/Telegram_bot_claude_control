import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';
import type { FakeLink } from '../testing/fakeLink.ts';
import { FakeBrowser, FakePushPc } from './fakePush.ts';
import { pushes, renewPush } from './push.ts';

// What goes wrong around the switches: two taps at once, a slow PC, a lock in the middle.

let browser: FakeBrowser;
let pcs: { mercy: FakePushPc; girni: FakePushPc };
beforeEach(() => { browser = new FakeBrowser().install(); browser.permission = 'granted'; pcs = { mercy: new FakePushPc(1), girni: new FakePushPc(2) }; });
afterEach(() => { browser.remove(); vi.restoreAllMocks(); pushes.set({}); replace([]); });

/** The page "This app" with PCs that need `wait` for each answer. */
function open(wait = 0): Record<'mercy' | 'girni', FakeLink> {
  const { links } = renderApp(['mercy', 'settings', 'app']);
  for (const name of ['mercy', 'girni'] as const) {
    links[name].root = async (id, args, proof) => {
      if (wait) await new Promise((later) => { setTimeout(later, wait); });
      return pcs[name].act(id, args, proof?.secret);
    };
  }
  return links;
}
const find = (name: string) => screen.getByRole('switch', { name });
const isOn = (name: string) => find(name).getAttribute('aria-checked') === 'true';
const both = (links: Record<'mercy' | 'girni', FakeLink>) => act(async () => { await Promise.all([renewPush(links.mercy), renewPush(links.girni)]); });

test('two switches one right after the other are both kept', async () => {
  pcs.mercy.kinds = ['access', 'change', 'job', 'disk', 'away'];
  const links = open(60);
  await both(links);
  await act(async () => { fireEvent.click(find('A disk is nearly full')); fireEvent.click(find('A change went back')); });
  await waitFor(() => expect(isOn('A change went back')).toBe(false));
  expect(isOn('A disk is nearly full')).toBe(false);
  expect(pcs.mercy.kinds).toEqual(['access', 'job', 'away']);
});

test('a PC that is locked again shows nothing of what it tells, only its row to unlock it', async () => {
  pcs.mercy.kinds = ['access', 'job'];
  const links = open();
  await both(links);
  expect(screen.getByText('What mercy tells you here')).toBeTruthy();
  await act(async () => links.mercy.set({ state: 'locked', unlocked: false }));
  expect(screen.getByText('Unlock mercy to see and change it')).toBeTruthy();
  expect(screen.queryByText('What mercy tells you here')).toBeNull();
  expect(screen.queryByRole('button', { name: 'Send a test' })).toBeNull();
});

test('an emptied field of the quiet hours is named as what it is', async () => {
  pcs.mercy.kinds = ['access'];
  const links = open();
  await both(links);
  await act(async () => { fireEvent.click(find('Quiet hours')); });
  await waitFor(() => expect(screen.getByLabelText('To')).toBeTruthy());
  fireEvent.change(screen.getByLabelText('To'), { target: { value: '' } });
  expect(screen.getByText('Both need a time.')).toBeTruthy();
  expect((screen.getByRole('button', { name: 'Save' }) as HTMLButtonElement).disabled).toBe(true);
});

test('until the PC has answered its switch works, and does not say "off"', async () => {
  pcs.mercy.kinds = ['access'];
  const links = open(80);
  await act(async () => { await new Promise((later) => { setTimeout(later, 20); }); });
  expect(find('Notifications of mercy').getAttribute('aria-busy')).toBe('true');
  await both(links);
  await waitFor(() => expect(find('Notifications of mercy').getAttribute('aria-busy')).toBeNull());
  expect(isOn('Notifications of mercy')).toBe(true);
});
