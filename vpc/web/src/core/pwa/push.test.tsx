import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';
import type { FakeLink } from '../testing/fakeLink.ts';
import { FakeBrowser, FakePushPc } from './fakePush.ts';
import { pushes, renewPush } from './push.ts';

let browser: FakeBrowser;
let mercy: FakePushPc;
let girni: FakePushPc;
beforeEach(() => { browser = new FakeBrowser().install(); mercy = new FakePushPc(1); girni = new FakePushPc(2); });
afterEach(() => { browser.remove(); vi.restoreAllMocks(); pushes.set({}); replace([]); });

/** Lets this PC answer `push.*`. What the seal held stands in `link.ran` too. */
function answers(link: FakeLink, pc: FakePushPc): void {
  const { root } = link;
  link.root = async (id, args, proof) => {
    await root(id, args, proof);
    return id.startsWith('push.') ? pc.act(id, args, proof?.secret) : true;
  };
}
async function open(options = {}) {
  const app = renderApp(['mercy', 'settings', 'app'], options);
  answers(app.links.mercy, mercy);
  answers(app.links.girni, girni);
  await act(async () => { await Promise.all([renewPush(app.links.mercy), renewPush(app.links.girni)]); });
  return app;
}
const flip = (name: string) => act(async () => { fireEvent.click(screen.getByRole('switch', { name })); });
const press = (name: string) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const sets = (link: FakeLink) => link.ran.filter(({ id }) => id === 'push.set');
const isOn = (name: string) => screen.getByRole('switch', { name }).getAttribute('aria-checked') === 'true';
async function switchedOn(pc: string): Promise<void> {
  await flip(`Notifications of ${pc}`);
  await waitFor(() => expect(isOn(`Notifications of ${pc}`)).toBe(true));
}

test('the first switch asks the browser and hands the subscription over sealed, with the kinds that are on at first', async () => {
  const { links } = await open();
  expect([isOn('Notifications of mercy'), isOn('Notifications of girni'), browser.asked]).toEqual([false, false, 0]);
  expect(screen.queryByText('What mercy tells you here')).toBeNull();
  await switchedOn('mercy');
  expect(browser.asked).toBe(1);
  const [set] = sets(links.mercy);
  expect(set.args).toEqual({ kinds: ['access', 'change', 'job', 'disk', 'away'] });
  expect(set.secret).toEqual({ endpoint: browser.subs.get('/')!.endpoint, p256dh: expect.stringMatching(/^[\w-]{87}$/), auth: expect.stringMatching(/^[\w-]{22}$/) });
  expect(browser.subs.get('/')!.key).toBe(mercy.key);
  expect(links.mercy.ran.filter(({ id }) => id.startsWith('push.')).every(({ signed }) => signed)).toBe(true);
  expect(screen.getByText('What mercy tells you here')).toBeTruthy();
  expect(isOn('girni does not answer')).toBe(true);
  expect(isOn('mercy\'s own notifications')).toBe(false);
  expect(screen.getByText('They can show private messages on the lock screen.')).toBeTruthy();
});

test('each PC has a registration and a key of its own', async () => {
  const { links } = await open();
  await switchedOn('mercy');
  await switchedOn('girni');
  expect([...browser.subs].map(([scope, sub]) => [scope, sub!.key])).toEqual([['/', mercy.key], ['/push/girni/', girni.key]]);
  expect((sets(links.girni)[0].secret as { endpoint: string }).endpoint).not.toBe((sets(links.mercy)[0].secret as { endpoint: string }).endpoint);
});

test('kinds and quiet hours are sent as chosen, without the address', async () => {
  const { links } = await open();
  await switchedOn('mercy');
  await flip('A disk is nearly full');
  await waitFor(() => expect(isOn('A disk is nearly full')).toBe(false));
  await flip('Quiet hours');
  await waitFor(() => expect(screen.getByLabelText('From')).toBeTruthy());
  fireEvent.change(screen.getByLabelText('To'), { target: { value: '06:15' } });
  await press('Save');
  fireEvent.change(screen.getByLabelText('To'), { target: { value: '22:30' } });
  expect((screen.getByRole('button', { name: 'Save' }) as HTMLButtonElement).disabled).toBe(true);
  await flip('Quiet hours');
  const kinds = ['access', 'change', 'job', 'away'];
  expect(sets(links.mercy).slice(1).map(({ args, secret }) => [args, secret])).toEqual([
    [{ kinds }, undefined], [{ kinds, quiet: '22:30-07:00' }, undefined], [{ kinds, quiet: '22:30-06:15' }, undefined], [{ kinds, quiet: '' }, undefined],
  ]);
});

test('after Lock everything the same subscription is handed in again at the next unlock, without a tap', async () => {
  const { links } = await open();
  await switchedOn('mercy');
  const { endpoint } = browser.subs.get('/')!;
  mercy.endpoint = null;                                         // Lock everything on the PC
  await act(() => renewPush(links.mercy));
  expect(mercy.endpoint).toBe(endpoint);
  expect(sets(links.mercy).at(-1)!.args).toEqual({ kinds: mercy.kinds });
  const before = sets(links.mercy).length;
  await act(() => renewPush(links.mercy));
  expect(sets(links.mercy)).toHaveLength(before);                // nothing new, nothing sent
  expect(browser.asked).toBe(1);
});

test('a lost subscription and a new key of the PC are renewed too', async () => {
  const { links } = await open();
  await switchedOn('girni');
  browser.subs.set('/push/girni/', null);
  await act(() => renewPush(links.girni));
  expect(girni.endpoint).toBe(browser.subs.get('/push/girni/')!.endpoint);
  girni.key = new FakePushPc(9).key;
  await act(() => renewPush(links.girni));
  expect(browser.subs.get('/push/girni/')!.key).toBe(girni.key);
  expect(girni.endpoint).toBe(browser.subs.get('/push/girni/')!.endpoint);
});

test('a browser that wants a tap for it gets the row, and the tap repairs it', async () => {
  browser.permission = 'granted';
  mercy.kinds = ['job'];
  browser.refuses = new DOMException('needs a gesture', 'NotAllowedError');
  await open();
  expect(screen.getByText('They have to be switched on again.')).toBeTruthy();
  expect(isOn('Notifications of mercy')).toBe(false);
  browser.refuses = null;
  await switchedOn('mercy');
  expect(mercy.kinds).toEqual(['job']);                          // his choice stays
  expect(screen.queryByText('They have to be switched on again.')).toBeNull();
});

test('a browser that has taken its yes back does not look as if it still told him anything', async () => {
  const { links } = await open();
  await switchedOn('mercy');
  browser.permission = 'default';
  await act(() => renewPush(links.mercy));
  expect(screen.getByText('They have to be switched on again.')).toBeTruthy();
  expect(isOn('Notifications of mercy')).toBe(false);
  await switchedOn('mercy');
  expect(browser.asked).toBe(2);
});

test('a PC that goes away meanwhile is no fault of the browser', async () => {
  const { links } = await open();
  await switchedOn('mercy');
  mercy.fails = new VpcError('offline', '');
  await act(() => renewPush(links.mercy));
  expect(screen.queryByText('They have to be switched on again.')).toBeNull();
});

test('a PC that never had them switched on is not subscribed by itself', async () => {
  browser.permission = 'granted';
  const { links } = await open();
  expect([...browser.subs.values()].filter(Boolean)).toEqual([]);
  expect(sets(links.mercy)).toEqual([]);
});

test('switching off ends it on the PC and in the browser', async () => {
  const { links } = await open();
  await switchedOn('mercy');
  await flip('Notifications of mercy');
  await waitFor(() => expect(isOn('Notifications of mercy')).toBe(false));
  expect(links.mercy.ran.some(({ id }) => id === 'push.off')).toBe(true);
  await waitFor(() => expect(browser.subs.get('/')).toBeNull());
  expect(screen.queryByText('What mercy tells you here')).toBeNull();
});

test('he says no to the browser: nothing is sent, and the page says where to allow it', async () => {
  browser.answer = 'denied';
  const { links } = await open();
  await flip('Notifications of mercy');
  expect(await screen.findByText('Notifications are blocked for this page')).toBeTruthy();
  expect(screen.getByText('Allow them in the settings of the browser or the computer, then come back here.')).toBeTruthy();
  expect(sets(links.mercy)).toEqual([]);
});

test('the PC refuses the push service of this browser: its words show, and nothing looks switched on', async () => {
  const { links } = await open();
  const { act: real } = mercy;
  mercy.act = async (id, args, secret) => {
    if (id === 'push.set') throw new VpcError('refused', 'This browser uses a push service that mercy does not know.');
    return real(id, args, secret);
  };
  await flip('Notifications of mercy');
  expect(await screen.findByText('This browser uses a push service that mercy does not know.')).toBeTruthy();
  expect(isOn('Notifications of mercy')).toBe(false);
  expect(links.mercy.ran.length).toBeGreaterThan(0);
});

test('the test says that it was sent and where to look, or what went wrong and what to do', async () => {
  await open();
  await switchedOn('mercy');
  await press('Send a test');
  expect(await screen.findByText(/^Sent\. Did it arrive\? If not, look into the settings of the computer/)).toBeTruthy();
  expect(mercy.tests).toBe(1);
  const { act: real } = mercy;
  mercy.act = async (id, args, secret) => { if (id === 'push.test') throw new VpcError('failed', 'The push service said 500.'); return real(id, args, secret); };
  await press('Send a test');
  expect(await screen.findByText('The push service said 500. Try once more; if it says the same, switch mercy off and on here.')).toBeTruthy();
});

test('the browser\'s question closed without an answer is said, not swallowed', async () => {
  browser.answer = 'default';
  const { links } = await open();
  await flip('Notifications of mercy');
  expect(await screen.findByText('Not switched on: the browser’s question was closed without an answer.')).toBeTruthy();
  expect(sets(links.mercy)).toEqual([]);
});

test('quiet hours that start when they end say why they cannot be saved', async () => {
  await open();
  await switchedOn('mercy');
  await flip('Quiet hours');
  await waitFor(() => expect(screen.getByLabelText('From')).toBeTruthy());
  fireEvent.change(screen.getByLabelText('To'), { target: { value: '22:30' } });
  expect(screen.getByText('From and To have to be two different times.')).toBeTruthy();
  fireEvent.change(screen.getByLabelText('To'), { target: { value: '22:45' } });
  expect(screen.queryByText('From and To have to be two different times.')).toBeNull();
});

test('a PC that has no notifications has no switch, and with no PC there the page says so', async () => {
  const { links } = await open();
  await act(async () => links.girni.set({ actions: new Map() }));
  expect(screen.queryByRole('switch', { name: 'Notifications of girni' })).toBeNull();
  expect(screen.getByRole('switch', { name: 'Notifications of mercy' })).toBeTruthy();
  await act(async () => links.mercy.set({ actions: new Map() }));
  expect(screen.queryByText('Notifications on this computer')).toBeNull();
  await act(async () => { links.mercy.set({ state: 'offline' }); links.girni.set({ state: 'offline' }); });
  expect(screen.getByText('No PC answers just now')).toBeTruthy();
});

test('a locked PC is unlocked first, and a browser "only for today" has no such section', async () => {
  const { links } = await open();
  await act(async () => links.girni.set({ state: 'locked', unlocked: false }));
  expect(screen.queryByRole('switch', { name: 'Notifications of girni' })).toBeNull();
  await act(async () => { fireEvent.click(screen.getByText('Unlock girni to see and change it')); });
  expect(await screen.findByText('The PIN of girni')).toBeTruthy();
  await act(async () => links.mercy.set({ guest: true }));
  expect(screen.queryByText('Notifications on this computer')).toBeNull();
  expect(screen.queryByText('Install as an app')).toBeNull();
});
