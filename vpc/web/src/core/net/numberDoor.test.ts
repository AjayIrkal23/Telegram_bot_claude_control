import { beforeEach, expect, test, vi } from 'vitest';
import { b64u } from '../lib/bytes.ts';
import { makeDeviceKey } from '../lib/crypto.ts';
import { fakeNet, tamper, type FakeNet } from '../testing/fakeNet.ts';
import type { LinkEvent } from '../types/link.ts';
import { numberAnswer, type Asked } from './handshake.ts';
import type { PcLink } from './link.ts';
import type { Wire } from './wire.ts';

const until = (link: PcLink, state: string) => vi.waitFor(() => expect(link.get().state).toBe(state), { timeout: 5000, interval: 5 });
const who = (own: boolean) => ({ browser: 'chrome', os: 'windows', own });
const quiet = () => new Promise((done) => { setTimeout(done, 60); });

beforeEach(() => { vi.unstubAllGlobals(); });

/** The connection breaks just when the PC lets the browser in: `ready` never arrives. */
function breakAtReady(net: FakeNet): void {
  let once = true;
  tamper(net.pcs.mercy, (text) => {
    if (!once || !text.includes('"t":"ready"')) return text;
    once = false;
    net.pcs.mercy.drop();
    return '';
  });
}

test('"Cancel" while the PC is still being called: nobody is asked, and no connection stays open', async () => {
  const net = await fakeNet({}, 'web');
  const link = net.link('mercy');
  await link.connect();
  const asking = link.askByNumber(who(true)).catch(() => {});
  link.cancelNumber();
  await asking;
  await quiet();
  expect(net.pcs.mercy.waiting).toBeNull();
  expect(net.pcs.mercy.clients.size).toBe(0);
  expect(link.get().number).toBeNull();
});

test('asked twice at once there is one request, and the number shown is the one that counts', async () => {
  const net = await fakeNet({}, 'web');
  const link = net.link('mercy');
  await link.connect();
  await Promise.allSettled([link.askByNumber(who(true)), link.askByNumber(who(true))]);
  await quiet();
  expect(net.pcs.mercy.clients.size).toBe(1);
  expect(link.get().number).toMatchObject({ number: net.pcs.mercy.waiting!.number, state: 'waiting' });
});

test('when too many ask, only a request with the code from his phone gets a number', async () => {
  const net = await fakeNet({}, 'web');
  const link = net.link('mercy');
  await link.connect();
  net.pcs.mercy.crowded = '48291307';
  await expect(link.askByNumber(who(true))).rejects.toMatchObject({ code: 'busy' });
  await link.askByNumber({ ...who(true), window: '48291307' });
  expect(link.get().number).toMatchObject({ number: net.pcs.mercy.waiting!.number, state: 'waiting' });
});

test.each([true, false])('a connection that breaks while the number waits does not end the waiting (own: %s)', async (own) => {
  const net = await fakeNet({}, 'web');
  const link = net.link('mercy');
  await link.connect();
  await link.askByNumber(who(own));
  net.pcs.mercy.drop();
  await vi.waitFor(() => expect(net.pcs.mercy.waiting!.resumed).toBe(1), { timeout: 5000 });
  expect(link.get().number?.state).toBe('waiting');
  await net.pcs.mercy.waiting!.answer(true);
  await until(link, 'ready');
  expect(link.get()).toMatchObject({ number: null, guest: !own });
}, 10_000);

test.each([true, false])('let in, and the connection breaks before the PC has said so: it comes in by its key, and is welcomed (own: %s)', async (own) => {
  const net = await fakeNet({}, 'web');
  const link = net.link('mercy');
  const events: LinkEvent[] = [];
  link.on((event) => events.push(event));
  await link.connect();
  breakAtReady(net);                         // before the socket is opened that will break
  await link.askByNumber(who(own));
  await net.pcs.mercy.waiting!.answer(true);
  await until(link, 'ready');
  expect(link.get()).toMatchObject({ unlocked: true, number: null, guest: !own });
  expect(events).toEqual([{ type: 'connected', own }]);
}, 10_000);

test('a PC that was started again and does not know the request any more has not said no', async () => {
  const net = await fakeNet({}, 'web');
  const link = net.link('mercy');
  await link.connect();
  await link.askByNumber(who(true));
  net.pcs.mercy.waiting = null;
  net.pcs.mercy.drop(1012);
  await vi.waitFor(() => expect(link.get().number?.state).toBe('expired'), { timeout: 5000 });
}, 10_000);

/** An answer that comes `left` ms before the number runs out here. */
async function noAt(left: number): Promise<unknown> {
  const wire = { expect: async () => ({ t: 'web_result', approved: false }) } as unknown as Wire;
  const asked: Asked = { req: 'r', number: '1234 5678', until: Date.now() + left, rootPub: b64u(new Uint8Array(65)), host: 'pc.docketrun.in' };
  return numberAnswer(wire, await makeDeviceKey(), asked, true).catch((error) => error.extra.refused);
}

test('a number that ran out is not called a no: the PC sends the same answer for both', async () => {
  expect(await noAt(200_000)).toBe(true);
  expect(await noAt(500)).toBe(false);
  expect(await noAt(-300)).toBe(false);
});
