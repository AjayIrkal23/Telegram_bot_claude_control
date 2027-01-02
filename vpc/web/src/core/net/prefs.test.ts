import { expect, inject, test, vi } from 'vitest';
import { utf8 } from '../lib/bytes.ts';
import { startApp } from '../state/app.ts';
import { toasts } from '../state/overlays.ts';
import { followPrefs, getPref, setPref } from '../state/prefs.ts';
import { fakeNet, paired, type FakeNet } from '../testing/fakeNet.ts';
import type { PcLink } from './link.ts';

const FREE = { haptics: false, 'files.awake': false };
const KEPT = { 'term.cmd.all': [{ name: 'db', text: 'mysql -phunter2' }], 'term.keys': { first: ['text:hunter2'], second: [] }, 'a key of tomorrow': 'hunter2' };
const PIN = '246813';

/** The page with these links, as `start` joins them. */
function open(...links: PcLink[]): void {
  startApp({ pc: 'mercy', build: '', bot: '', caa: true, pcs: inject('registry').pcs }, links, []);
  links.forEach(followPrefs);
}
const given = (link: PcLink) => link.get().ready!.prefs;
const locked = (link: PcLink) => vi.waitFor(() => expect(link.get().unlocked).toBe(false));

test.each(['tg', 'web'] as const)('what he has set comes with the unlock and goes with the lock (%s)', async (door) => {
  const net = await fakeNet({ mercy: { prefs: { ...FREE, ...KEPT } } }, door);
  const link = await paired(net, 'mercy', false);
  open(link);
  await link.connect();
  expect(given(link)).toEqual(FREE);
  expect([getPref('haptics', true), getPref('term.keys', null)]).toEqual([false, null]);

  await link.unlock({ pin: utf8(PIN) });
  expect(given(link)).toEqual({ ...FREE, ...KEPT });
  expect(getPref('term.keys', null)).toEqual(KEPT['term.keys']);
  await link.request('vpc.prefs.set', { key: 'term.cmd.all', value: '[{"name":"new","text":"hunter3"}]' });
  expect(given(link)['term.cmd.all']).toEqual([{ name: 'new', text: 'hunter3' }]);
  setPref('search.recent', ['hunter4']);

  net.pcs.mercy.lock('idle');
  await locked(link);
  expect(given(link)).toEqual(FREE);
  expect(['term.cmd.all', 'term.keys', 'a key of tomorrow', 'search.recent'].map((key) => getPref(key, null))).toEqual([null, null, null, null]);
  expect(getPref('haptics', true)).toBe(false);

  await link.unlock({ pin: utf8(PIN) });
  expect(getPref('term.keys', null)).toEqual(KEPT['term.keys']);
});

test('what the other PC has given stays while that one is unlocked', async () => {
  const net = await fakeNet({ mercy: { prefs: { 'only mercy': 1 } }, girni: { prefs: { 'only girni': 2 } } });
  const [mercy, girni] = [await paired(net, 'mercy'), await paired(net, 'girni')];
  open(mercy, girni);
  await Promise.all([mercy.connect(), girni.connect()]);
  setPref('search.pins', ['a']);
  net.pcs.mercy.lock('lock_all');
  await locked(mercy);
  expect(['only mercy', 'only girni', 'search.pins'].map((key) => getPref(key, null))).toEqual([null, 2, ['a']]);
  net.pcs.girni.lock('lock_all');
  await locked(girni);
  expect(['only girni', 'search.pins'].map((key) => getPref(key, null))).toEqual([null, null]);
});

test('a window that another one has unlocked forgets too, and so does a device that was removed', async () => {
  const net = await fakeNet({ mercy: { prefs: KEPT } });
  const link = await paired(net, 'mercy', false);
  open(link);
  await link.connect();
  net.pcs.mercy.devices.forEach((device) => { device.until = Date.now() / 1000 + 600; });
  net.pcs.mercy.send({ t: 'prefs', prefs: KEPT });                  // the PIN was typed in the other window
  await vi.waitFor(() => expect([link.get().state, getPref('term.keys', null)]).toEqual(['ready', KEPT['term.keys']]));
  net.pcs.mercy.lock('idle');
  await vi.waitFor(() => expect(getPref('term.keys', null)).toBeNull());

  await link.unlock({ pin: utf8(PIN) });
  net.pcs.mercy.send({ t: 'refused', code: 'door_closed', msg: '' });
  await locked(link);
  expect(given(link)).toEqual({});
  expect(getPref('term.keys', null)).toBeNull();
});

test('a setting that the PC does not keep is said, and not lost without a word', async () => {
  const refuse = () => { throw { code: 'bad_args', msg: 'value: at most 4000 characters' }; };
  const net = await fakeNet({ mercy: { acts: { 'vpc.prefs.set': refuse } } });
  const link = await paired(net, 'mercy');
  open(link);
  await link.connect();
  setPref('term.keys', 'x'.repeat(5000));
  await vi.waitFor(() => expect(toasts.get().map(({ text, pc }) => [text, pc])).toEqual([['mercy did not keep this setting. value: at most 4000 characters', 'mercy']]));
});

const keptAt = (net: FakeNet, name: string) => net.pcs[name].ran.filter(({ act }) => act === 'vpc.prefs.set').map(({ args }) => [args.key, JSON.parse(args.value)]);

test('what he switches while a PC is locked reaches it with its unlock, once, and is not lost at the next opening', async () => {
  const net = await fakeNet({ mercy: { prefs: FREE } });
  const link = await paired(net, 'mercy', false);
  open(link);
  await link.connect();
  setPref('haptics', true);
  expect(keptAt(net, 'mercy')).toEqual([]);
  await link.unlock({ pin: utf8(PIN) });
  await vi.waitFor(() => expect(keptAt(net, 'mercy')).toEqual([['haptics', true]]));
  net.pcs.mercy.lock('idle');
  await locked(link);
  await link.unlock({ pin: utf8(PIN) });
  await new Promise((done) => { setTimeout(done, 30); });
  expect(keptAt(net, 'mercy')).toHaveLength(1);
});

test('a PC that was away while the other one took a setting gets it when it is back', async () => {
  const net = await fakeNet();
  const [mercy, girni] = [await paired(net, 'mercy'), await paired(net, 'girni')];
  open(mercy, girni);
  await Promise.all([mercy.connect(), girni.connect()]);
  net.pcs.girni.online = false;
  net.pcs.girni.drop();
  await vi.waitFor(() => expect(girni.get().state).toBe('offline'));
  setPref('files.split', 0.3);
  setPref('files.split', 0.4);
  await vi.waitFor(() => expect(keptAt(net, 'mercy')).toHaveLength(2));
  net.pcs.girni.online = true;
  window.dispatchEvent(new Event('online'));
  await vi.waitFor(() => expect(keptAt(net, 'girni')).toEqual([['files.split', 0.4]]));
  expect(toasts.get()).toEqual([]);
});

test('a setting that is a text stays the text that it is', async () => {
  const net = await fakeNet({ mercy: { prefs: { note: '007', word: 'true' } } });
  const link = await paired(net, 'mercy');
  open(link);
  await link.connect();
  expect([getPref('note', null), getPref('word', null)]).toEqual(['007', 'true']);
});

test('a lock does not bring back what a free one was before he changed it', async () => {
  const net = await fakeNet({ mercy: { prefs: FREE } });
  const link = await paired(net, 'mercy');
  open(link);
  await link.connect();
  setPref('haptics', true);
  net.pcs.mercy.lock('idle');
  await locked(link);
  expect(getPref('haptics', false)).toBe(true);
});
