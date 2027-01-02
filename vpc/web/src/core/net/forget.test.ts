import { afterEach, beforeEach, expect, inject, test, vi } from 'vitest';
import { startApp } from '../state/app.ts';
import { fakeNet, paired } from '../testing/fakeNet.ts';
import { forgetKept } from './forget.ts';

const [mercy, girni] = inject('registry').pcs;
const PLACES = ['vpc-code:', 'vpc-term:', 'vpc-screen:', 'vpc-files:', 'vpc.no-passkey.', 'vpc-an-area-of-tomorrow:'];

beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['setTimeout', 'clearTimeout'] }); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

function fill(): void {
  for (const { name, host } of [mercy, girni]) {
    PLACES.forEach((place) => localStorage.setItem(place + name, '{"files":[]}'));
    localStorage.setItem(`vpc.seen.${host}`, '1');
    sessionStorage.setItem(`vpc-claude-login:${name}`, '{}');
  }
  localStorage.setItem('vpc-term:font', '15');
  localStorage.setItem('vpc-sent-to', JSON.stringify({ pc: 'mercy', folders: { mercy: ['/home/mercy/a'], girni: ['/data'] } }));
  localStorage.setItem('another-app:mercy', 'x');
}
const left = (storage: Storage) => Object.keys(storage).sort();

test('everything that is kept for a PC goes, also of an area that nobody told the core about; the other PC and the rest stay', () => {
  fill();
  forgetKept(mercy);
  expect(left(localStorage)).toEqual(['another-app:mercy', 'vpc-sent-to', 'vpc-term:font', `vpc.seen.${girni.host}`, ...PLACES.map((place) => `${place}girni`)].sort());
  expect(left(sessionStorage)).toEqual(['vpc-claude-login:girni']);
  expect(JSON.parse(localStorage.getItem('vpc-sent-to')!)).toEqual({ folders: { girni: ['/data'] } });
});

test('a PC whose name is the end of another one\'s name takes nothing of that one along', async () => {
  const pcs = [{ ...mercy, name: 'pc', host: 'pc.example.org' }, { ...girni, name: 'office-pc', host: 'office-pc.example.org' }];
  startApp({ pc: 'pc', build: '', bot: '', caa: true, pcs }, [], []);
  const deleteDatabase = vi.fn();
  vi.stubGlobal('indexedDB', { deleteDatabase, databases: async () => [{ name: 'vpc-drafts-pc' }, { name: 'vpc-drafts-office-pc' }] });
  for (const { name } of pcs) localStorage.setItem(`vpc-code:${name}`, '{"files":["/a"]}');
  forgetKept(pcs[0]);
  await vi.waitFor(() => expect(deleteDatabase.mock.calls).toEqual([['vpc-drafts-pc']]));
  expect(left(localStorage)).toEqual(['vpc-code:office-pc']);
  localStorage.setItem('vpc-code-office-pc', '1');
  forgetKept(pcs[0]);
  expect(left(localStorage)).toEqual(['vpc-code-office-pc', 'vpc-code:office-pc']);
});

test('what a closing page still writes goes as well', async () => {
  forgetKept(mercy);
  localStorage.setItem('vpc-code:mercy', '{}');
  await vi.advanceTimersByTimeAsync(1100);
  expect(localStorage.getItem('vpc-code:mercy')).toBeNull();
});

test('the databases of that PC go, and the drafts also where the browser does not list them', async () => {
  const deleteDatabase = vi.fn();
  vi.stubGlobal('indexedDB', { deleteDatabase, databases: async () => [{ name: 'vpc' }, { name: 'vpc-share' }, { name: 'vpc-drafts-mercy' }, { name: 'vpc-drafts-girni' }, { name: 'vpc-notes-mercy' }] });
  forgetKept(mercy);
  await vi.waitFor(() => expect(deleteDatabase.mock.calls.flat().sort()).toEqual(['vpc-drafts-mercy', 'vpc-notes-mercy']));
  deleteDatabase.mockClear();
  vi.stubGlobal('indexedDB', { deleteDatabase });
  forgetKept(girni);
  await vi.waitFor(() => expect(deleteDatabase.mock.calls).toEqual([['vpc-drafts-girni']]));
});

test('a PC that took this device off its list is forgotten that way', async () => {
  vi.useRealTimers();
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  fill();
  net.pcs.mercy.devices.clear();
  await link.connect();
  await vi.waitFor(() => expect(localStorage.getItem('vpc-code:mercy')).toBeNull());
  expect(localStorage.getItem('vpc-code:girni')).not.toBeNull();
});
