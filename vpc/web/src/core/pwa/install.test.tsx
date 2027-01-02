import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { canInstall, catchInstall, installWay } from '../shell/install.ts';
import { getConfig, startApp } from '../state/app.ts';
import { holdPage } from '../state/hold.ts';
import { replace } from '../state/nav.ts';
import { renderApp, renderArea } from '../testing.tsx';
import { enterTelegram, leaveTelegram } from '../testing/fakeTelegram.ts';
import { readClient } from '../telegram/telegram.ts';
import { FakeBrowser, FakePushPc } from './fakePush.ts';
import { Notifications } from './Notifications.tsx';
import { offerNext } from './offers.tsx';
import { mayOffer, noteOffer, openAnew } from './opening.ts';
import { pushes } from './push.ts';

const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 19_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.2 Mobile/15E148 Safari/604.1';
const MAC = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.2 Safari/605.1.15';
const ANDROID = 'Mozilla/5.0 (Linux; Android 16; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36';
const DESK = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36';
const FIREFOX = 'Mozilla/5.0 (X11; Linux x86_64; rv:152.0) Gecko/20100101 Firefox/152.0';

function client(agent: string, { touch = 0, standalone = false } = {}): void {
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(agent);
  Object.defineProperty(navigator, 'maxTouchPoints', { configurable: true, value: touch });
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: standalone && query.includes('standalone'), addEventListener() {}, removeEventListener() {} }));
  readClient();
}
beforeEach(openAnew);
afterEach(() => {
  leaveTelegram();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, 'maxTouchPoints');
  Reflect.deleteProperty(navigator, 'serviceWorker');
  readClient();
  canInstall.set(false);
  pushes.set({});
  replace([]);
});

test.each([
  ['iPhone, Safari', IPHONE, {}, false, 'ios'], ['iPad that calls itself a Mac', MAC, { touch: 5 }, false, 'ios'], ['Safari on a Mac', MAC, {}, false, 'mac'],
  ['Chrome that offered it', ANDROID, {}, true, 'offered'], ['Edge on a computer that offered it', `${DESK} Edg/159.0`, {}, true, 'offered'], ['Chrome without an offer', DESK, {}, false, 'menu'],
  ['Firefox on a computer', FIREFOX, {}, false, 'never'], ['Firefox on Android', 'Mozilla/5.0 (Android 16; Mobile; rv:152.0) Gecko/152.0 Firefox/152.0', {}, false, 'menu'],
  ['opened as an app', ANDROID, { standalone: true }, true, 'installed'], ['installed on an iPhone', IPHONE, { standalone: true }, false, 'installed'],
  ['Telegram\'s own browser on Android', `${ANDROID} Telegram-Android/13.4 (Google Pixel 9; Android 16; SDK 36; HIGH)`, {}, false, 'inside'],
  ['a web view on Android', ANDROID.replace('Pixel 9)', 'Pixel 9; wv)'), {}, false, 'inside'], ['a web view on an iPhone', IPHONE.replace(' Safari/604.1', ''), {}, false, 'inside'],
])('%s', (_, agent, how, offered, way) => {
  client(agent, how);
  expect(installWay(offered)).toBe(way);
});

test.each([
  [IPHONE, false, 'Open Assist from the Home Screen and connect it there: the installed app has a key of its own.'],
  [DESK, true, 'Opens like an app, full screen, with its own icon.'],
  [FIREFOX, false, 'This browser cannot install it. Chrome and Edge can.'],
  [`${ANDROID} Telegram-Android/13.4 (X; LOW)`, false, 'This is a browser inside another app, which cannot install it. Open pc.docketrun.in in Chrome.'],
])('the row says the one next step', (agent, offered, text) => {
  client(agent);
  canInstall.set(offered);
  renderApp(['mercy', 'settings', 'app']);
  expect(document.body.textContent).toContain(text);
});

test('the offer of the browser is kept, and used at his tap only', async () => {
  client(DESK);
  catchInstall();
  const prompt = vi.fn(async () => {});
  const event = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), { prompt, userChoice: Promise.resolve({ outcome: 'accepted' }) });
  window.dispatchEvent(event);
  expect(event.defaultPrevented).toBe(true);
  renderApp(['mercy', 'settings', 'app']);
  expect(prompt).not.toHaveBeenCalled();
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Install' })); });
  expect(prompt).toHaveBeenCalledTimes(1);
  expect(canInstall.get()).toBe(false);
});

test('inside Telegram both rows lead to the browser', () => {
  enterTelegram();
  renderApp(['mercy', 'settings', 'app']);
  expect(screen.getByText('As an app of its own: open it in the browser and install it there.')).toBeTruthy();
  expect(screen.getByText(/^Here the chat tells you when somebody wants in or a change went back\./)).toBeTruthy();
  expect(screen.getAllByRole('button', { name: 'Open in browser' })).toHaveLength(2);
  expect(screen.queryByRole('switch', { name: /Notifications of/ })).toBeNull();
});

test('notifications on an iPhone need the installed app, and a browser without them says which has them', () => {
  client(IPHONE);
  const { unmount } = renderArea(<Notifications />);
  expect(screen.getByText('Install the app first')).toBeTruthy();
  unmount();
  const app = renderApp(['mercy', 'settings', 'app']);
  expect(screen.getAllByText('Add to Home Screen')).toHaveLength(1);            // the steps, once, above it
  app.unmount();
  client(FIREFOX);
  renderArea(<Notifications />);
  expect(screen.getByText('This browser has none')).toBeTruthy();
});

test('an iPhone inside another app has no three steps above, so it is sent to Safari', () => {
  client(IPHONE.replace(' Safari/604.1', ''));
  renderArea(<Notifications />);
  expect(screen.getByText('An iPhone or iPad gives notifications to installed apps only. Open pc.docketrun.in in Safari first.')).toBeTruthy();
});

test.each([
  ['an iPad', MAC, 5, 'tablet'], ['a tablet with Android', ANDROID.replace(' Mobile', ''), 5, 'tablet'], ['a phone', ANDROID, 5, 'phone'], ['a computer', DESK, 0, 'computer'],
])('%s is called what it is', (_, agent, touch, name) => {
  client(agent, { touch });
  renderArea(<Notifications />);
  expect(screen.getByText(`Notifications on this ${name}`)).toBeTruthy();
});

// --- what the app offers by itself

const offer = (name: string) => screen.queryByRole('dialog', { name });
const NOTIFY = 'Notifications here?';
const INSTALL = 'Install Docketrun Assist';

async function unlockedIn(agent: string, how: { standalone?: boolean } = {}) {
  client(agent, how);
  const browser = new FakeBrowser();
  const pcs = { mercy: new FakePushPc(1), girni: new FakePushPc(2) };
  const app = renderApp([]);
  browser.install();
  for (const name of ['mercy', 'girni'] as const) app.links[name].root = (id, args, proof) => pcs[name].act(id, args, proof?.secret);
  return { ...app, browser, pcs };
}
/** The offer comes when nothing has been in the way for a moment. */
const next = async (link: Parameters<typeof offerNext>[0]) => { await act(async () => { void offerNext(link); await new Promise((later) => { setTimeout(later, 900); }); }); };

test('installing is offered once, and never again after "Not now"', async () => {
  const { links } = await unlockedIn(ANDROID);
  canInstall.set(true);
  await next(links.mercy);
  expect(offer(INSTALL)).not.toBeNull();
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Not now' })); });
  await waitFor(() => expect(offer(INSTALL)).toBeNull());
  openAnew();
  await next(links.mercy);
  expect(offer(INSTALL)).toBeNull();
});

test('the offer closes by itself when the app was installed from the browser\'s own menu', async () => {
  const { links } = await unlockedIn(ANDROID);
  canInstall.set(true);
  await next(links.mercy);
  expect(offer(INSTALL)).not.toBeNull();
  await act(async () => { window.dispatchEvent(new Event('appinstalled')); });
  await waitFor(() => expect(offer(INSTALL)).toBeNull());
});

test('no sheet lies over "This app", which shows the same: it comes the next time, elsewhere', async () => {
  const { links } = await unlockedIn(IPHONE);
  await act(async () => replace(['mercy', 'settings', 'app']));
  await next(links.mercy);
  expect(offer(INSTALL)).toBeNull();
  await act(async () => replace([]));
  await next(links.mercy);
  expect(offer(INSTALL)).not.toBeNull();
});

test('the installed app asks for notifications once and switches them on for every PC that is unlocked', async () => {
  const { links, browser, pcs } = await unlockedIn(ANDROID, { standalone: true });
  await act(async () => links.girni.set({ unlocked: false }));
  await next(links.mercy);
  expect(screen.getByText('Shall your PCs tell you here when a job has ended or somebody wants in?')).toBeTruthy();
  expect(browser.asked).toBe(0);
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Switch on' })); });
  await waitFor(() => expect(pcs.mercy.endpoint).toBeTruthy());
  expect([browser.asked, pcs.girni.endpoint]).toEqual([1, null]);
  openAnew();
  pcs.mercy.kinds = null;
  await next(links.mercy);
  expect(offer(NOTIFY)).toBeNull();
});

test('with one PC the question about notifications names it', async () => {
  const { links } = await unlockedIn(ANDROID, { standalone: true });
  startApp(getConfig(), [links.mercy], []);
  await next(links.mercy);
  expect(screen.getByText('Shall mercy tell you here when a job has ended or somebody wants in?')).toBeTruthy();
});

test('the offer goes on to the next PC when one of them refuses, and says so for that one', async () => {
  const { links, pcs } = await unlockedIn(ANDROID, { standalone: true });
  const { act: real } = pcs.mercy;
  pcs.mercy.act = async (id, args, secret) => {
    if (id === 'push.set') throw new VpcError('refused', 'This browser uses a push service that mercy does not know.');
    return real(id, args, secret);
  };
  await next(links.mercy);
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Switch on' })); });
  await waitFor(() => expect(pcs.girni.endpoint).toBeTruthy());
  expect(await screen.findByText('This browser uses a push service that mercy does not know.')).toBeTruthy();
  expect(await screen.findByText(/^Switched on\./)).toBeTruthy();
});

test.each(['default', 'denied'] as const)('the browser\'s answer "%s" to the offer is not passed over in silence: it does not come again', async (answer) => {
  const { links, browser, pcs } = await unlockedIn(ANDROID, { standalone: true });
  browser.answer = answer;
  await next(links.mercy);
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Switch on' })); });
  expect(await screen.findByText('Not switched on. Later you find it under Settings, This app.')).toBeTruthy();
  await waitFor(() => expect(offer(NOTIFY)).toBeNull());
  expect(pcs.mercy.endpoint).toBeNull();
});

test('one opening brings one offer: none after the passkey, none over a terminal, none only for today, none after a lock', async () => {
  const { links } = await unlockedIn(ANDROID, { standalone: true });
  noteOffer();
  await next(links.mercy);
  expect(offer(NOTIFY)).toBeNull();
  openAnew();
  const end = holdPage();
  await next(links.mercy);
  end();
  expect(offer(NOTIFY)).toBeNull();
  await act(async () => links.girni.set({ guest: true }));
  await next(links.mercy);
  expect(offer(NOTIFY)).toBeNull();
  await act(async () => { links.girni.set({ guest: false }); links.mercy.set({ unlocked: false }); });
  await next(links.mercy);
  expect(offer(NOTIFY)).toBeNull();
  expect(mayOffer()).toBe(true);
  await act(async () => links.mercy.set({ unlocked: true }));
  await next(links.mercy);
  expect(offer(NOTIFY)).not.toBeNull();
});
