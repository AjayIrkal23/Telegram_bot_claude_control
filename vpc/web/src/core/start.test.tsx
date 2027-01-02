/** The start of the page and another name of a PC (contracts 27.8): noted once it is connected, followed at the next start. */
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { expect, inject, test, vi } from 'vitest';
import { indexedDbStore } from './net/keyring.ts';
import { followKeeping, start } from './start.tsx';
import { getLinks, startApp } from './state/app.ts';
import { fakeDatabases } from './testing/fakeDatabases.ts';
import { fakeNet, paired } from './testing/fakeNet.ts';

// The offer that follows an unlock waits for a quiet moment with a timer, which would outlive this file and then fail the run.
vi.mock('./pwa/busy.ts', async (original) => ({ ...(await original<object>()), calm: () => new Promise(() => {}) }));

const mercy = inject('registry').pcs[0];

test('the page of the first PC reaches all of them, the page of a PC that belongs to another only that one', async () => {
  await fakeNet();
  const [first, second] = inject('registry').pcs;
  for (const [own, reached] of [[second.name, [second.name]], [first.name, [first.name, second.name]]] as const) {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => ({ pc: own, build: '', bot: '', caa: true, pcs: [first, second] }) })));
    await start(document.createElement('div'), []);
    expect(getLinks().map(({ pc }) => pc.name)).toEqual(reached);
  }
});

test('"Try again" while the PC does not answer asks it at once, and says when that came to nothing', async () => {
  const root = document.body.appendChild(document.createElement('div'));
  const asked = vi.fn(async () => { throw new TypeError('offline'); });
  vi.stubGlobal('fetch', asked);
  void start(root, []);
  const again = await screen.findByRole('button', { name: 'Try again' });
  expect([asked.mock.calls.length, screen.queryByText(/Still no answer/)]).toEqual([1, null]);
  fireEvent.click(again);
  expect(await screen.findByText(/^Still no answer at \d\d:\d\d:\d\d\.$/)).toBeTruthy();
  expect(asked).toHaveBeenCalledTimes(2);
  root.remove();
});

test('a start that gets no settings names the PC and the way to the other one, for a browser that was in before', async () => {
  const net = await fakeNet();
  await paired(net, mercy.name);
  const link = net.link(mercy.name);
  const other = inject('registry').pcs[1];
  const here = { ...link.pc, host: window.location.host };
  startApp({ pc: mercy.name, build: '', bot: '', caa: true, pcs: [here, other] }, [link], []);
  followKeeping([link]);
  await link.connect();
  await waitFor(() => expect(localStorage.getItem('vpc.pcs')).toContain(other.host));
  vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('offline'); }));
  const opened = vi.spyOn(window, 'open').mockReturnValue(null);
  const root = document.body.appendChild(document.createElement('div'));
  void start(root, []);
  expect(await screen.findByText(`${mercy.name} does not answer`)).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: `Open ${other.name}'s page` }));
  expect(opened).toHaveBeenCalledWith(`https://${other.host}/`, '_blank', 'noopener');
  opened.mockRestore();
  localStorage.removeItem('vpc.pcs');
  root.remove();
});

test('what is kept under the old name of a PC is there when the page starts with the new one', async () => {
  const net = await fakeNet();
  await paired(net, mercy.name);
  vi.stubGlobal('indexedDB', fakeDatabases());
  const kept = indexedDbStore();
  for (const key of ['device', `pc:${mercy.host}`]) await kept.set(key, await net.store.get(key));
  const config = (name: string) => ({ pc: name, build: '', bot: '', caa: true, pcs: [{ ...mercy, name }] });
  let now = config(mercy.name);
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => now })));
  await start(document.createElement('div'), []);
  await waitFor(async () => expect(await kept.get(`name:${mercy.host}`)).toBe(mercy.name));
  localStorage.setItem(`vpc-code:${mercy.name}`, '{}');
  now = config('studio');
  await start(document.createElement('div'), []);
  expect(localStorage.getItem('vpc-code:studio')).toBe('{}');
  // Its link is up before the file ends: a connect that the end of the file cuts off fails the whole run.
  await waitFor(() => expect(getLinks()[0].get().state).toBe('ready'));
});
