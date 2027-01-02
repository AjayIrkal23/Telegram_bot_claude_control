import { beforeEach, expect, test, vi } from 'vitest';
import { setActive } from '../state/visible.ts';
import { fakeNet, paired, tamper, type FakeNet } from '../testing/fakeNet.ts';
import type { PcLink } from './link.ts';

const until = (link: PcLink, state: string) => vi.waitFor(() => expect(link.get().state).toBe(state), { timeout: 3000, interval: 5 });
const back = () => window.dispatchEvent(new Event('online'));
const job = (id: string, progress: number) => ({ id, kind: 'pkg.apt.upgrade', title: id, state: 'running' as const, progress, line: '', started: 0, root: false });

beforeEach(() => { vi.unstubAllGlobals(); });

/** The next login is answered like this, the ones after it as always. */
function refuseOnce(net: FakeNet, code: string): void {
  let once = true;
  tamper(net.pcs.mercy, (text) => {
    if (!once || !text.includes('"t":"ready"')) return text;
    once = false;
    return JSON.stringify({ t: 'refused', code, msg: 'That did not work.' });
  });
}

test.each(['failed', 'timeout', 'busy', 'bad_args'])('trouble on the PC at the login (%s) passes: it is tried again, and nobody has to connect this device anew', async (code) => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  const states: string[] = [];
  link.subscribe(() => states.push(link.get().state));
  refuseOnce(net, code);
  await link.connect();
  expect(link.get()).toMatchObject({ state: 'offline', refusal: null });
  back();
  await until(link, 'ready');
  expect(states).not.toContain('unpaired');          // on that word the editor drops the open files
});

test('a refusal ends the unlock with its time', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  expect(link.get().unlockedUntil).not.toBeNull();
  net.pcs.mercy.send({ t: 'refused', code: 'door_closed', msg: '' });
  await until(link, 'unpaired');
  expect(link.get()).toMatchObject({ unlocked: false, unlockedUntil: null });
});

test('two jobs keep their places while they go on, so that the line that names the first does not jump between them', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  const seen = new Set<string>();
  link.subscribe(() => { if (link.get().jobs.length === 2) seen.add(link.get().jobs.map(({ id }) => id).join()); });
  for (const progress of [0.1, 0.2, 0.3]) for (const id of ['upgrade', 'copy']) net.pcs.mercy.send({ t: 'job', job: job(id, progress) });
  await vi.waitFor(() => expect(link.get().jobs.map((one) => one.progress)).toEqual([0.3, 0.3]));
  expect([...seen]).toEqual(['upgrade,copy']);
});

test('the end of one question does not take away the one that is open now', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  const ask = (id: string, kind: string) => net.pcs.mercy.send({ t: 'ask', ask: { id, kind, device: 'Headset' } });
  ask('second', 'confirm');
  await vi.waitFor(() => expect(link.get().ask?.id).toBe('second'));
  ask('first', 'done');
  net.pcs.mercy.send({ t: 'job', job: job('after', 0.1) });               // what came before it has been read
  await vi.waitFor(() => expect(link.get().jobs).toHaveLength(1));
  expect(link.get().ask?.id).toBe('second');
  ask('second', 'done');
  await vi.waitFor(() => expect(link.get().ask).toBeNull());
});

test('a phone that lost its network forgets at the end of the unlock what only an unlocked page may hold', async () => {
  const net = await fakeNet({ mercy: { prefs: { haptics: true, 'term.cmd.all': [{ name: 'db', text: 'mysql -phunter2' }] } } });
  const link = await paired(net, 'mercy');
  net.pcs.mercy.devices.forEach((device) => { device.until = Date.now() / 1000 + 0.4; });
  await link.connect();
  net.pcs.mercy.online = false;
  net.pcs.mercy.drop();
  await until(link, 'offline');
  expect(link.get()).toMatchObject({ unlocked: true, ready: { prefs: { 'term.cmd.all': expect.anything() } } });      // a short gap changes nothing
  await new Promise((done) => { setTimeout(done, 450); });
  back();
  await vi.waitFor(() => expect(link.get()).toMatchObject({ state: 'offline', unlocked: false, unlockedUntil: null }));
  expect(link.get().ready?.prefs).toEqual({ haptics: true });
});

test('a page that he sees again after the end of the unlock has forgotten before it asks the PC', async () => {
  const net = await fakeNet({ mercy: { prefs: { 'term.keys': 'hunter2' } } });
  const link = await paired(net, 'mercy');
  net.pcs.mercy.devices.forEach((device) => { device.until = Date.now() / 1000 + 0.3; });
  await link.connect();
  net.pcs.mercy.online = false;
  net.pcs.mercy.drop();
  await until(link, 'offline');
  setActive(false);
  await new Promise((done) => { setTimeout(done, 350); });
  expect(link.get().unlocked).toBe(true);
  setActive(true);
  expect(link.get()).toMatchObject({ unlocked: false, unlockedUntil: null });
  expect(link.get().ready!.prefs).toEqual({});
});

test('another network is there: the way to the PC is tried at once, not at the next beat', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  const beats = () => net.pcs.mercy.heard.filter(({ t, topic }) => t === 'sub' && topic === 'identity').length;
  expect(beats()).toBe(0);
  back();
  await vi.waitFor(() => expect(beats()).toBe(1));
});
