/**
 * The web login against the real PCs (contracts 25) with the app's own code on the browser's side: it signs in with the
 * password, only looks, reaches the other PC with a pass, gets its control from the phone by its number, gets to a
 * terminal, and is thrown out while its page is open. vitest's jsdom stands for the browser (testing/realStack.ts).
 */
import { afterAll, beforeAll, describe, expect, inject, onTestFailed, test, vi } from 'vitest';
import { b64u, utf8 } from '../lib/bytes.ts';
import { able, realStack, type RealStack } from '../testing/realStack.ts';
import type { Pc } from '../types/pc.ts';
import { Keyring, memoryStore } from './keyring.ts';
import { PcLink } from './link.ts';
import { wirePasses } from './pass.ts';

const USER = 'blue.heron-73';
const PASSWORD = 'nine kettles hum at dawn 42';
const NEW_PASSWORD = 'seven boats rest under fog 19';

const eventually = (check: () => unknown) => vi.waitFor(async () => { await check(); }, { timeout: 20_000, interval: 25 });

describe.skipIf(!able())('the web login against the real PCs', () => {
  let real: RealStack;

  beforeAll(async () => {
    real = await realStack();
    await real.admin('login_set', { user: USER, password: PASSWORD });
  }, 120_000);
  afterAll(async () => { await real.stop(); }, 60_000);

  /** His phone in Telegram, connected to both PCs, unlocked, the browser door open and girni taking mercy's login. */
  async function phone([mercy, girni]: Pc[]): Promise<PcLink> {
    const keys = new Keyring(memoryStore());
    const [mine, theirs] = [mercy, girni].map((pc) => new PcLink(pc, keys, { platform: 'android', initData: real.init_data }));
    for (const link of [mine, theirs]) {
      await link.connect();
      await link.pair((await real.admin('pair', {}, link.pc.name)).code, 'His phone');
      await link.unlock({ pin: utf8(real.pin) });
      await link.root('vpc.web.door', { open: true });
    }
    const { key } = await mine.root('vpc.login.get', {});
    await theirs.root('vpc.login.trust', { host: mercy.host, key, on: true }, { pin: utf8(real.pin) });
    await mine.root('vpc.login.show', { host: girni.host, root_pub: b64u((await keys.pairing(girni.host))!.rootPub) });
    return mine;
  }

  test('a browser signs in, looks at both PCs, gets control from the phone, reaches a terminal, and is thrown out', async () => {
    onTestFailed(async () => { console.log(await real.logs()); });
    const pcs = inject('registry').pcs;
    const his = await phone(pcs);
    const keys = new Keyring(memoryStore());
    const [mercy, girni] = pcs.map((pc) => new PcLink(pc, keys, { platform: 'browser', initData: '' }));
    wirePasses([mercy, girni], pcs[0].name, keys);
    await Promise.all([mercy.connect(), girni.connect()]);
    expect([mercy.get().state, girni.get().state]).toEqual(['unpaired', 'unpaired']);

    // 25.2: the name and the password go sealed; a wrong one keeps nothing
    await mercy.offer();
    expect(mercy.get().loginOffered).toBe(true);
    await expect(mercy.signIn(USER, 'not the right words at all', true)).rejects.toMatchObject({ code: 'wrong_login' });
    expect(await keys.pairing(mercy.pc.host)).toBeNull();
    await mercy.signIn(USER, PASSWORD, true);
    expect(mercy.get()).toMatchObject({ state: 'ready', unlocked: false, control: false, first: 'phone', temp: false });
    expect(mercy.get().lookUntil).toBeGreaterThan(Date.now() / 1000 + 86_400);
    const live = mercy.topic('live');
    live.subscribe(() => {});
    await eventually(() => expect(live.get().data).not.toBeNull());
    await expect(mercy.request('vpc.prefs.set', { key: 'haptics', value: 'false' })).rejects.toMatchObject({ code: 'need_phone' });
    await expect(mercy.unlock({ pin: utf8(real.pin) })).rejects.toMatchObject({ code: 'need_phone' });

    // 25.3: the PC that signed it in gives the pass, the other one only takes it
    await eventually(() => expect(girni.get().state).toBe('ready'));
    expect(girni.get()).toMatchObject({ unlocked: false, control: false });
    expect(girni.get().lookUntil).toBeLessThanOrEqual(Date.now() / 1000 + 3600);

    // 25.4: the first control, by the number that the phone types
    await mercy.askByNumber({ browser: 'chrome', os: 'linux', own: true });
    await his.root('vpc.web.approve', { number: mercy.get().number!.number }, { pin: utf8(real.pin) });
    await eventually(() => expect(mercy.get()).toMatchObject({ state: 'ready', control: true, unlocked: true, number: null }));

    // the way on to a terminal: locked, unlocked with the PIN in the browser, then the PC opens one
    await mercy.root('auth.lock', {});
    await eventually(() => expect(mercy.get().unlocked).toBe(false));
    await expect(mercy.request('term.new', { cols: 80, rows: 24 })).rejects.toMatchObject({ code: 'locked' });
    await mercy.unlock({ pin: utf8(real.pin) });
    const { id } = await mercy.request('term.new', { cols: 80, rows: 24 });
    expect((await mercy.request('term.attach', { id, cols: 80, rows: 24 })).ticket).toBeTruthy();

    // 25.5: a new password at the PC ends this login while the page is open, and the key of this browser goes
    await real.admin('login_set', { user: USER, password: NEW_PASSWORD });
    await eventually(() => expect(mercy.get()).toMatchObject({ state: 'unpaired', refusal: { code: 'revoked' }, lookUntil: null }));
    await eventually(async () => expect(await keys.pairing(mercy.pc.host)).toBeNull());
    await mercy.signIn(USER, NEW_PASSWORD, true);
    expect(mercy.get()).toMatchObject({ state: 'ready', control: false });

    // signing out takes the browser off the PC
    await mercy.root('auth.signout', {});
    await eventually(() => expect(mercy.get().state).toBe('unpaired'));
  }, 120_000);
});
