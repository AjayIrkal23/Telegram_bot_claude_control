/**
 * The channel of the app against the real front, door, vpc-agent and vpc-root on this machine, in their test mode
 * (testing/realStack.ts). Skipped without Go or vpc/.venv.
 */
import { afterAll, beforeAll, describe, expect, inject, onTestFailed, test, vi } from 'vitest';
import { utf8 } from '../lib/bytes.ts';
import { able, realStack, type RealStack } from '../testing/realStack.ts';
import type { LinkEvent } from '../types/link.ts';
import { Keyring, memoryStore } from './keyring.ts';
import { PcLink } from './link.ts';

describe.skipIf(!able())('against the real PC', () => {
  let real: RealStack;
  const admin = (cmd: string) => real.admin(cmd);

  beforeAll(async () => { real = await realStack(); }, 120_000);
  afterAll(async () => { await real.stop(); }, 60_000);

  const pc = () => inject('registry').pcs[0];
  const eventually = (check: () => unknown) => vi.waitFor(async () => { await check(); }, { timeout: 20_000, interval: 25 });
  const state = (link: PcLink, wanted: string) => eventually(() => expect(link.get().state).toBe(wanted));
  const back = () => window.dispatchEvent(new Event('online'));

  test('pairs, locks and unlocks, and learns what a closed door, a PC turned off and a removal mean', async () => {
    onTestFailed(async () => { console.log(await real.logs()); });
    const keyring = new Keyring(memoryStore());
    const phone = () => new PcLink(pc(), keyring, { platform: 'android', initData: real.init_data });
    const link = phone();
    await link.connect();
    expect(link.get().state).toBe('unpaired');
    await link.pair((await admin('pair')).code, 'Test phone');
    expect(link.get()).toMatchObject({ state: 'ready', unlocked: false, pinSet: true, methods: ['pin'] });

    await expect(link.request('vpc.prefs.set', { key: 'haptics', value: 'false' })).rejects.toMatchObject({ code: 'locked' });
    await expect(link.unlock({ pin: utf8('135790') })).rejects.toMatchObject({ code: 'wrong_pin', extra: { tries_left: 4 } });
    await link.unlock({ pin: utf8(real.pin) });
    await link.request('vpc.prefs.set', { key: 'haptics', value: 'false' });
    expect(link.get().ready?.prefs).toMatchObject({ haptics: false });
    await expect(link.request('vpc.prefs.set', { key: 'term.keys', value: 'x'.repeat(5000) })).rejects.toMatchObject({ code: 'bad_args' });
    const devices = link.topic('devices');
    devices.subscribe(() => {});
    await eventually(() => expect(devices.get().data).toMatchObject({ rows: [{ label: 'Test phone', this: true }] }));
    expect((await link.root('vpc.audit', { limit: 20 })).rows.length).toBeGreaterThan(0);

    // Another window of this phone: what one does to the unlock, both show.
    const other = phone();
    await other.connect();
    expect(other.get()).toMatchObject({ state: 'ready', unlocked: true });
    const events: LinkEvent[] = [];
    link.on((event) => events.push(event));
    await other.root('auth.lock', {});
    await eventually(() => expect(link.get().unlocked).toBe(false));
    expect(events).toContainEqual(expect.objectContaining({ type: 'locked' }));
    await other.unlock({ pin: utf8(real.pin) });
    await eventually(() => expect(link.get()).toMatchObject({ unlocked: true, state: 'ready' }));

    // A browser, and the door for browsers closed in front of it: it keeps its key and comes back.
    // The unlock of the other window gave this one no epoch (6.2): it took a new session, so vpc-root takes what it signs now.
    await link.root('vpc.web.door', { open: true });
    const webKeys = new Keyring(memoryStore());
    const web = new PcLink(pc(), webKeys, { platform: 'browser', initData: '' });
    await web.connect();
    await web.pair((await admin('pair')).code, 'Test browser');
    expect(web.get()).toMatchObject({ state: 'locked', unlocked: false });
    await link.root('vpc.web.door', { open: false });
    await eventually(() => expect(web.get().refusal?.code).toBe('door_closed'));
    expect(await webKeys.pairing(pc().host)).not.toBeNull();
    await link.root('vpc.web.door', { open: true });
    back();
    await state(web, 'locked');

    // Turned off at the PC: it does not answer, and it has not forgotten anybody.
    await admin('off');
    await state(link, 'offline');
    expect(link.get().refusal).toBeNull();
    expect(await keyring.pairing(pc().host)).not.toBeNull();
    await admin('on');
    back();
    await state(link, 'ready');

    // Removed from the list: the next login says so, and the key goes.
    await link.unlock({ pin: utf8(real.pin) });
    await link.root('vpc.web.door', { open: true });
    back();
    await state(web, 'locked');
    const device = (await admin('devices')).rows.find((row: { label: string }) => row.label === 'Test browser').id;
    await link.root('vpc.devices.remove', { device });
    await eventually(() => expect(web.get().refusal?.code).toBe('revoked'));
    await eventually(async () => expect(await webKeys.pairing(pc().host)).toBeNull());
  }, 90_000);

  test('signs with the epoch of its unlock, which the real vpc-root asks of every signed action (6.2)', async () => {
    const link = new PcLink(pc(), new Keyring(memoryStore()), { platform: 'ios', initData: real.init_data });
    await link.connect();
    await link.pair((await admin('pair')).code, 'Second phone');
    await link.unlock({ pin: utf8(real.pin) });
    expect((await link.root('vpc.audit', { limit: 5 })).rows.length).toBeGreaterThan(0);
    await link.root('auth.lock', {});
    await link.unlock({ pin: utf8(real.pin) });         // a new epoch: what is signed now carries it
    expect((await link.root('vpc.audit', { limit: 5 })).rows.length).toBeGreaterThan(0);
  }, 60_000);
});
