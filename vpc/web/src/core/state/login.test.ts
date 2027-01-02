import { afterEach, expect, test, vi } from 'vitest';
import { b64u } from '../lib/bytes.ts';
import { Keyring, memoryStore } from '../net/keyring.ts';
import { FakeBrowser } from '../pwa/fakePush.ts';
import { workerFor } from '../pwa/worker.ts';
import { startApp } from './app.ts';
import { holdPage } from './hold.ts';
import { keep, keepAsUsual, keepForToday } from './keep.ts';
import { connectJoined, INVITED, listNews, watchPcs } from './pcs.ts';
import type { PcsTopic } from '../types/pcs.ts';
import type { Link, TopicHandle } from '../types/link.ts';
import type { Config, Pc } from '../types/pc.ts';

afterEach(() => { keepAsUsual(); localStorage.clear(); listNews.set(null); sessionStorage.clear(); vi.unstubAllGlobals(); });

test('"only for today" remembers in memory: nothing reaches the storage of the browser', () => {
  keep.setItem('a', '1');
  expect(localStorage.getItem('a')).toBe('1');
  keepForToday();
  keep.setItem('b', '2');
  expect(keep.getItem('b')).toBe('2');
  expect(localStorage.getItem('b')).toBeNull();
  expect(keep.getItem('a')).toBeNull();          // and what a stranger's browser had is not read into his session
});

const pc = (name: string) => ({ name, host: `${name}.test`, shared: false, letter: name[0], shape: 'circle', place: '' }) as Pc;

const settled = () => new Promise((done) => setTimeout(done, 10));

/**
 * The serving PC: its topic `pcs` says what the test tells it, and config.json then has `now`, with `called` as the new names.
 * `keys`: what this browser keeps; `part`: what is put over the list that the page was started with.
 */
function serving(loaded: string[], now: string[], called: Record<string, string> = {}, keys = new Keyring(memoryStore()), part: Partial<Config> = {}) {
  let tell = () => {};
  let data: unknown = null;
  const topic: TopicHandle = { get: () => ({ data, error: null, stale: false, at: 0 }), subscribe: (listener) => { tell = listener; return () => {}; } };
  const config: Config = { pc: loaded[0], build: '1', bot: '', caa: true, pcs: loaded.map(pc), ...part };
  const fresh = now.map((name) => ({ ...pc(name), name: called[name] ?? name }));
  startApp(config, [{ pc: pc(loaded[0]), topic: () => topic } as unknown as Link], []);
  vi.stubGlobal('fetch', vi.fn(async () => ({ json: async () => ({ ...config, pcs: fresh }) })));
  watchPcs(keys);
  return async () => { data = { peers: fresh.map(({ host, name }) => ({ host, name })) }; tell(); await settled(); };
}

/** A browser that is connected to these PCs: keys, the name, and when each was last seen. `kept`: which of them it still knows. */
async function browserOf(...names: string[]) {
  const store = memoryStore();
  const keys = new Keyring(store);
  for (const name of names) {
    await keys.keep(`${name}.test`, { key: await keys.deviceKey(), device: 'dev', rootPub: new Uint8Array([1]), own: true });
    await keys.follow(pc(name), true);
    localStorage.setItem(`vpc.seen.${name}.test`, '1');
  }
  const of = async (name: string) => [await store.get(`pc:${name}.test`), await store.get(`name:${name}.test`), localStorage.getItem(`vpc.seen.${name}.test`)].filter(Boolean).length;
  const kept = async () => (await Promise.all(names.map(async (name) => ({ name, parts: await of(name) })))).filter(({ parts }) => parts).map(({ name, parts }) => (parts === 3 ? name : `${name} in part`));
  return { keys, kept };
}

test('at the start of the page nothing is kept of a PC that is not on the list any more, and everything of the others', async () => {
  const { keys, kept } = await browserOf('studio', 'attic', 'shed');     // attic is only offline: it stands on the list
  serving(['studio', 'attic'], ['studio', 'attic'], {}, keys);
  await settled();
  expect(await kept()).toEqual(['studio', 'attic']);
});

test('also a key of "Only for today" goes, which lies in memory alone', async () => {
  const keys = new Keyring(memoryStore());
  await keys.keep('attic.test', { key: await keys.deviceKey(), device: 'dev', rootPub: new Uint8Array([1]), own: false });
  serving(['studio'], ['studio'], {}, keys);
  await settled();
  expect(await keys.pairing('attic.test')).toBeNull();
});

test.each([
  ['of a page that lists itself alone because another one lists all', { home: 'mercy.test' }],
  ['without the PC of this page', { pc: 'mercy' }],
  ['with a PC that has no address', { pcs: [pc('studio'), { name: 'attic' } as Pc] }],
])('a list that came only partly takes nothing away: one %s', async (_, part) => {
  const { keys, kept } = await browserOf('studio', 'attic', 'shed');
  serving(['studio'], ['studio'], {}, keys, part);
  await settled();
  expect(await kept()).toEqual(['studio', 'attic', 'shed']);
});

test('what is kept under a name stays when another PC has that name now', async () => {
  const { keys, kept } = await browserOf('studio', 'attic');
  localStorage.setItem('vpc-code:attic', 'x');
  startApp({ pc: 'studio', build: '1', bot: '', caa: true, pcs: [pc('studio'), { ...pc('attic'), host: 'new.test' }] }, [], []);
  watchPcs(keys);                                       // without a link to the serving PC there is still the start of the page
  await settled();
  expect([await kept(), localStorage.getItem('vpc-code:attic')]).toEqual([['studio'], 'x']);
});

test('a PC that is taken off while the page is open is forgotten at once, also while something is held', async () => {
  const browser = new FakeBrowser().install();
  const { keys, kept } = await browserOf('mercy', 'girni');
  const release = holdPage();
  const tell = serving(['mercy', 'girni'], ['mercy'], {}, keys);
  await workerFor('girni');                                  // notifications of it were allowed once
  await tell();
  expect([await kept(), [...browser.subs.keys()]]).toEqual([['mercy'], []]);
  browser.remove();
  release();
});

test.each([
  ['cannot be read', () => Promise.reject(new TypeError('no network'))],
  ['is no list', async () => ({ json: async () => ({ error: 'bad gateway' }) })],
  ['lacks the PC of this page', async () => ({ json: async () => ({ pc: 'mercy', pcs: [] }) })],
])('a new list that %s takes nothing away', async (_, answer) => {
  const { keys, kept } = await browserOf('mercy', 'girni');
  const tell = serving(['mercy', 'girni'], ['mercy'], {}, keys);
  vi.stubGlobal('fetch', vi.fn(answer));
  await tell();
  expect([await kept(), listNews.get()]).toEqual([['mercy', 'girni'], null]);
});

test('another list of PCs waits while something is held, and says who joined', async () => {
  const release = holdPage();
  await serving(['mercy'], ['mercy', 'studio'])();
  expect(listNews.get()?.text).toBe('studio is one of your PCs now. Load again to reach it.');
  release();
});

test('a PC that got another name is news like another list', async () => {
  const release = holdPage();
  await serving(['mercy', 'girni'], ['mercy', 'girni'], { girni: 'attic' })();
  expect(listNews.get()?.text).toBe('girni is called attic now. Load again to see it.');
  release();
});

test('the PC that joined with an invitation of this browser gets its key, and only one that accepts this page', async () => {
  startApp({ pc: 'studio', build: '1', bot: '', caa: true, pcs: [pc('studio')] }, [], []);
  const keys = new Keyring(memoryStore());
  const key = await keys.deviceKey();
  await keys.keep('studio.test', { key, device: 'dev', rootPub: new Uint8Array([1]), own: true });
  const rootPub = b64u(new Uint8Array([2, 3]));
  const since = Date.now() / 1000;
  const data = { peers: [{ host: 'attic.test', root_pub: rootPub, page: 'mine', since }, { host: 'shed.test', root_pub: rootPub, page: 'none', since }] } as unknown as PcsTopic;

  await connectJoined(keys, data);                                         // no invitation was made here
  expect(await keys.pairing('attic.test')).toBeNull();

  keep.setItem(INVITED, String(Date.now() / 1000 + 100));
  await connectJoined(keys, data);
  expect(await keys.pairing('attic.test')).toMatchObject({ device: 'dev', rootPub: new Uint8Array([2, 3]), own: true });
  expect(await keys.pairing('shed.test')).toBeNull();
});

test('the PC that joined is connected also when the page was loaded after it had joined, and no older one', async () => {
  const retry = vi.fn();
  startApp({ pc: 'studio', build: '1', bot: '', caa: true, pcs: ['studio', 'attic', 'shed'].map(pc) }, [{ pc: pc('attic'), retry } as unknown as Link], []);
  const keys = new Keyring(memoryStore());
  await keys.keep('studio.test', { key: await keys.deviceKey(), device: 'dev', rootPub: new Uint8Array([1]), own: true });
  const now = Date.now() / 1000;
  keep.setItem(INVITED, String(now + 86_000));                             // made a few minutes ago
  const peer = (host: string, since: number) => ({ host, since, page: 'mine', root_pub: b64u(new Uint8Array([2])) });
  await connectJoined(keys, { peers: [peer('attic.test', now), peer('shed.test', now - 90_000)] } as unknown as PcsTopic);
  expect(await keys.pairing('attic.test')).toMatchObject({ device: 'dev', own: true });
  expect(await keys.pairing('shed.test')).toBeNull();
  expect(retry).toHaveBeenCalledTimes(1);
});

test('a list that could not be fetched is asked for again with the next news', async () => {
  const release = holdPage();
  const tell = serving(['mercy'], ['mercy', 'studio']);
  const fine = fetch;
  vi.stubGlobal('fetch', vi.fn(fine).mockRejectedValueOnce(new TypeError('no network')));
  await tell();
  expect(listNews.get()).toBeNull();
  await tell();
  expect(listNews.get()?.text).toBe('studio is one of your PCs now. Load again to reach it.');
  release();
});

test('a PC that is taken off is said so, and a list that the page was loaded for already is left alone', async () => {
  const release = holdPage();
  await serving(['mercy', 'girni'], ['mercy'])();
  expect(listNews.get()?.text).toBe('girni is no longer one of your PCs.');
  listNews.set(null);
  sessionStorage.setItem('vpc.list', 'mercy.test=mercy');  // it was loaded anew for this list once
  await serving(['mercy', 'girni'], ['mercy'])();
  expect(listNews.get()).toBeNull();
  release();
});
