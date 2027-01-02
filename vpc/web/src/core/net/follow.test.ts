/** A PC that gets another name (contracts 27.8): what the browser keeps under the old one goes over, also an unsaved text. */
import { afterEach, expect, inject, test, vi } from 'vitest';
import { DraftStore } from '../../areas/code/lib/drafts.ts';
import { startApp } from '../state/app.ts';
import { fakeDatabases } from '../testing/fakeDatabases.ts';
import { Keyring, memoryStore } from './keyring.ts';

const [mercy, girni] = inject('registry').pcs;
const studio = { ...mercy, name: 'studio' };

afterEach(() => { vi.unstubAllGlobals(); });
const start = () => {
  vi.stubGlobal('indexedDB', fakeDatabases());
  startApp({ pc: 'studio', build: '', bot: '', caa: true, pcs: [studio, girni] }, [], []);
  return new Keyring(memoryStore());
};
const read = (key: string) => JSON.parse(localStorage.getItem(key)!);
const now = () => Date.now() / 1000;

test('everything kept under the old name stands under the new one, also an unsaved text', async () => {
  const keys = start();
  await keys.follow(mercy, true);                                    // a session while it was called so
  localStorage.setItem('vpc-code:mercy', '{"files":[{"path":"/a.ts","line":3}]}');
  localStorage.setItem('vpc-term:mercy', JSON.stringify({ list: [{ pc: 'mercy', id: 't1' }] }));
  localStorage.setItem('vpc-sent-to', JSON.stringify({ pc: 'mercy', folders: { mercy: ['/a'], girni: ['/data'] } }));
  localStorage.setItem('vpc-code:girni', '{}');
  sessionStorage.setItem('vpc-claude-login:mercy', '{"step":"code"}');
  await new DraftStore('mercy').put('/a.ts', { text: 'not saved yet', sha256: 'x', at: now() });
  await keys.follow(studio, false);
  expect(Object.keys(localStorage).sort()).toEqual(['vpc-code:girni', 'vpc-code:studio', 'vpc-sent-to', 'vpc-term:studio']);
  expect(read('vpc-code:studio')).toEqual({ files: [{ path: '/a.ts', line: 3 }] });
  expect(read('vpc-term:studio')).toEqual({ list: [{ pc: 'studio', id: 't1' }] });
  expect(read('vpc-sent-to')).toEqual({ pc: 'studio', folders: { studio: ['/a'], girni: ['/data'] } });
  expect(sessionStorage.getItem('vpc-claude-login:studio')).toBe('{"step":"code"}');
  expect([...await new DraftStore('studio').all()].map(([path, draft]) => [path, draft.text])).toEqual([['/a.ts', 'not saved yet']]);
  expect(await new DraftStore('mercy').all()).toEqual(new Map());
});

test('what stands under the new name already is newer and stays', async () => {
  const keys = start();
  await keys.follow(mercy, true);
  await new DraftStore('mercy').put('/a.ts', { text: 'old', sha256: 'x', at: now() });
  await new DraftStore('studio').put('/a.ts', { text: 'new', sha256: 'x', at: now() });
  localStorage.setItem('vpc-screen:mercy', '{"old":true}');
  localStorage.setItem('vpc-screen:studio', '{"old":false}');
  await keys.follow(studio, false);
  expect((await new DraftStore('studio').all()).get('/a.ts')?.text).toBe('new');
  expect(Object.keys(localStorage)).toEqual(['vpc-screen:studio']);
  expect(read('vpc-screen:studio')).toEqual({ old: false });
});

test('a PC whose name is also a word of a record keeps that record whole', async () => {
  const keys = start();
  await keys.follow({ ...mercy, name: 'pc' }, true);                  // a name that the setup allows
  localStorage.setItem('vpc-sent-to', JSON.stringify({ pc: 'pc', folders: { pc: ['/a'] } }));
  await keys.follow(studio, false);
  expect(read('vpc-sent-to')).toEqual({ pc: 'studio', folders: { studio: ['/a'] } });
});

test('a browser that is not kept gets no note of a name, and then nothing moves', async () => {
  const keys = start();
  localStorage.setItem('vpc-code:mercy', '{}');
  await keys.follow(mercy, false);
  await keys.follow(studio, false);
  expect(Object.keys(localStorage)).toEqual(['vpc-code:mercy']);
});
