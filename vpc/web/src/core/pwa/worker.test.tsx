import { act, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { newBuild } from '../shell/newBuild.ts';
import { getConfig } from '../state/app.ts';
import { currentPath, replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';
import { fakeNet, paired, tamper } from '../testing/fakeNet.ts';
import type { AreaDef } from '../types/area.ts';
import { FakeBrowser } from './fakePush.ts';
import { Whole } from './Started.tsx';
import { dropWorker, followLaunches, openAddress, renewWorkers, startWorker, workerFor } from './worker.ts';

const HOME = 'https://pc.docketrun.in';
const areas = ['overview', 'terminal', 'files'].map((id) => ({ id, tab: id, title: id, icon: () => null, order: 1, Page: () => <p>{id}</p> }) as unknown as AreaDef);
let browser: FakeBrowser;
beforeEach(() => { browser = new FakeBrowser().install(); });
afterEach(() => { browser.remove(); vi.restoreAllMocks(); newBuild.set(null); replace([]); delete document.documentElement.dataset.started; });

test('one registration for the page, one more for each other PC, and never the one around it by mistake', async () => {
  renderApp([], { areas });
  await startWorker();
  expect([...browser.subs.keys()]).toEqual(['/']);
  expect((await workerFor('girni')).scope).toBe(`${HOME}/push/girni/`);
  expect((await workerFor('mercy')).scope).toBe(`${HOME}/`);
  expect([...browser.subs.keys()]).toEqual(['/', '/push/girni/']);
});

test('a PC that is taken off leaves no worker, and the one around it stays', async () => {
  renderApp([], { areas });
  await startWorker();
  await workerFor('girni');
  await dropWorker('studio');                              // it never had one
  expect([...browser.subs.keys()]).toEqual(['/', '/push/girni/']);
  await dropWorker('girni');
  expect([...browser.subs.keys()]).toEqual(['/']);
});

test('a tap on a notification goes to its page without loading anything', async () => {
  const { links } = renderApp(['mercy', 'files'], { areas });
  await startWorker();
  for (const [to, path] of [
    ['/?pc=girni&view=terminal', ['girni', 'terminal']], ['/?pc=mercy&view=activity', ['mercy', 'settings', 'activity']], ['/?pc=mercy&view=approve', ['mercy', 'settings', 'paired', 'approve']],
    ['/', []], ['/?pc=mercy&view=nonsense', []], ['/?pc=mercy&view=overview', ['mercy', 'overview']],
  ] as [string, string[]][]) {
    await act(async () => browser.say({ t: 'open', to: `${HOME}${to}` }));
    expect(currentPath()).toEqual(path);
  }
  await act(async () => {
    browser.say({ t: 'open', to: 'https://evil.example/?pc=girni&view=terminal' });
    browser.say({ t: 'open', to: 'javascript:alert(1)' });
    browser.say({ t: 'open' });
    browser.say(null);
    browser.say({ t: 'other', to: `${HOME}/` });
  });
  expect(currentPath()).toEqual(['mercy', 'overview']);
  expect([...links.mercy.ran, ...links.girni.ran].filter(({ id }) => id !== 'vpc.audit')).toEqual([]);
});

test('the page says that it has heard the tap: the worker loads a page anew that does not answer', async () => {
  renderApp(['mercy', 'files'], { areas });
  await startWorker();
  const port = { postMessage: vi.fn() };
  await act(async () => browser.say({ t: 'open', to: `${HOME}/?pc=girni&view=terminal` }, [port]));
  expect(port.postMessage).toHaveBeenCalledTimes(1);
  await act(async () => browser.say({ t: 'other' }, [port]));
  expect(port.postMessage).toHaveBeenCalledTimes(1);
});

test('"Lock everything" on a notification asks and locks nothing by itself', async () => {
  const { links } = renderApp(['mercy', 'files'], { areas });
  await act(async () => openAddress(`${HOME}/?view=lock`));
  expect(await screen.findByText(/^Lock everything on mercy and girni\?/)).toBeTruthy();
  expect(currentPath()).toEqual([]);
  expect([...links.mercy.ran, ...links.girni.ran].some(({ id }) => id === 'vpc.lock_all')).toBe(false);
});

test('a shortcut of the installed app goes to its page in the window that is open', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let launch: (params: { targetURL?: string }) => void = () => {};
  vi.stubGlobal('launchQueue', { setConsumer: (consumer: typeof launch) => { launch = consumer; } });
  renderApp(['mercy', 'files'], { areas });
  followLaunches();
  await act(async () => { launch({ targetURL: window.location.href }); launch({}); });
  expect(currentPath()).toEqual(['mercy', 'files']);              // that was the opening of this window
  await act(async () => launch({ targetURL: `${HOME}/?pc=girni&view=terminal` }));
  expect(currentPath()).toEqual(['girni', 'terminal']);
  await act(async () => { vi.advanceTimersByTime(4000); launch({ targetURL: window.location.href }); });
  expect(currentPath()).toEqual([]);
});

test('every opening fills the offline page anew: the PC may have been updated while the app was closed', async () => {
  renderApp([], { areas });
  await startWorker();
  expect(browser.messages).toEqual([{ t: 'renew' }]);
});

test('another version of the page renews every worker and the names on the offline page', async () => {
  renderApp([], { areas });
  await workerFor('mercy');
  await workerFor('girni');
  await renewWorkers();
  expect([browser.updates, browser.messages]).toEqual([2, [{ t: 'renew' }]]);
});

// --- page and PC do not fit

test.each([['higher', 2, 'app'], ['lower', 0, 'pc']])('a PC with a %s number of the protocol hears nothing from this page', async (_, v, behind) => {
  const net = await fakeNet({}, 'web');
  tamper(net.pcs.girni, (text) => text.replace('"t":"hello","v":1', `"t":"hello","v":${v}`));
  const link = await paired(net, 'girni');
  await link.connect();
  expect(link.get()).toMatchObject({ state: 'offline', outdated: behind });
  expect(net.pcs.girni.heard).toEqual([]);
});

const card = (name: string) => within(screen.getByText(name, { selector: 'b' }).closest('[data-pc]') as HTMLElement);

test('its column on Home offers the update when there is one, else its own page and where the installer is', async () => {
  const { links } = renderApp([], { areas });
  await act(async () => links.girni.set({ state: 'offline', outdated: 'app' }));
  expect(card('girni').getByText('girni and this page do not fit: one of the two is not updated. Update it: Your PCs › girni › Download the installer.')).toBeTruthy();
  expect(card('girni').getByRole('button', { name: 'Open girni\'s page' })).toBeTruthy();
  await act(async () => newBuild.set({ build: '2099-01-01.1', what: [] }));
  expect(card('girni').getByText('This page is too old for girni.')).toBeTruthy();
  expect(card('girni').getByRole('button', { name: 'Update now' })).toBeTruthy();
  await act(async () => links.girni.set({ outdated: 'pc' }));                 // a newer page would not fit it either
  expect(card('girni').queryByRole('button', { name: 'Update now' })).toBeNull();
});

// --- when the page itself is broken

test('a page that stands says so on <html>, and one that breaks shows the ways that are left', () => {
  renderApp([], { areas });
  expect(getConfig().pcs).toHaveLength(2);
  const { unmount } = render(<Whole><p>the app</p></Whole>);
  expect(document.documentElement.dataset.started).toBe('');
  unmount();
  delete document.documentElement.dataset.started;
  vi.spyOn(console, 'error').mockImplementation(() => {});
  const Broken = () => { throw new Error('a fault in the new version'); };
  const { container } = render(<Whole><Broken /></Whole>);
  expect(document.documentElement.dataset.started).toBeUndefined();
  expect(container.textContent).toBe('This page does not start.Load againThe chat in Telegram works meanwhile.girni: pc-girni.docketrun.in');
  expect([...container.querySelectorAll('a')].map((link) => link.getAttribute('href'))).toEqual(['', 'https://pc-girni.docketrun.in/']);
});
