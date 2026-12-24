import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../../../core/index.ts';
import { replace } from '../../../../core/state/nav.ts';
import { holds } from '../../../../core/state/hold.ts';
import type { FakeLink } from '../../../../core/testing/fakeLink.ts';
import { sumOf } from '../lib/sum.ts';
import { pickedFiles, pickedFolder } from '../lib/tree.ts';
import { data, Disk, file, line, twoPcs } from '../testing/disk.ts';
import type { Picked } from '../types.ts';
import * as control from './control.ts';
import { clearQueue, onOver, queue } from './store.ts';

let mercy: Disk;
let girni: Disk;
let links: Record<string, FakeLink>;
const items = () => queue.get().items;
const ids = () => items().map(({ id }) => id);
const states = () => items().map(({ name, state }) => `${name} ${state}`);
const send = (picked: Picked | File[], more = {}) => control.send(Array.isArray(picked) ? pickedFiles(picked) : picked, { pc: 'mercy', dir: { path: '/d' }, ...more });
const really = globalThis.setTimeout;
/** Lets everything run that waits for nothing, after `ms` on the clock: until for a while nothing has changed. The checksums are made on other threads. */
const settle = async (ms = 0) => {
  await vi.advanceTimersByTimeAsync(ms);
  for (let quiet = 0, seen: unknown = null; quiet < 12; quiet += 1) {
    await new Promise((done) => { really(done, 1); });
    await vi.advanceTimersByTimeAsync(0);
    const now = [queue.get(), mercy.asked.length, girni.asked.length, line.sent.length, line.open].map((one) => (typeof one === 'number' ? one : JSON.stringify(one))).join();
    if (now !== seen) { quiet = 0; seen = now; }
  }
};
const online = () => window.dispatchEvent(new Event('online'));
const same = async (path: string, bytes: Uint8Array, disk = mercy) => expect(await sumOf(new Blob([disk.files.get(path)! as BlobPart]))).toBe(await sumOf(new Blob([bytes as BlobPart])));

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  ({ mercy, girni, links } = twoPcs());
  replace([]);
});
afterEach(async () => {
  control.stop(ids());
  queue.get().batches.forEach(({ id }) => control.dropBatch(id));
  clearQueue();
  await settle(300);
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('one file', () => {
  it('goes on at the byte that the PC names after the line broke, and arrives whole', async () => {
    line.breaks = [1200, 0, 1800];
    const told = vi.fn();
    const end = onOver(told);
    send([file('film.mp4')]);
    await settle();
    expect(states()).toEqual(['film.mp4 again']);
    expect(mercy.files.size).toBe(0);
    for (let i = 0; i < 6; i += 1) await settle(4000);
    expect(states()).toEqual(['film.mp4 done']);
    expect(line.sent.map(({ offset, bytes }) => [offset, bytes])).toEqual([[0, 1200], [1200, 0], [1200, 1800], [3000, 2000]]);
    await same('/d/film.mp4', data(5000));
    expect(told).toHaveBeenCalledOnce();
    expect(mercy.of('files.upload')).toHaveLength(1);                         // its address goes on by itself
    end();
  });

  it('is asked for anew when its address is over', async () => {
    line.breaks = [1200];
    send([file('film.mp4')]);
    await settle();
    mercy.forget();
    await settle(1000);
    await settle(1000);
    expect(states()).toEqual(['film.mp4 done']);
    expect(mercy.of('files.upload')).toHaveLength(2);
    expect(line.sent.map(({ offset }) => offset)).toEqual([0, 1200]);
  });

  it('is only done when the PC has compared it, and a damaged one is sent once more', async () => {
    line.spoil = 1;
    send([file('a')]);
    await settle();
    expect(states()).toEqual(['a again']);
    expect(mercy.files.size).toBe(0);
    await settle(1000);
    expect(states()).toEqual(['a done']);
    await same('/d/a', data(5000));
    line.spoil = 9;
    send([file('b')]);
    await settle();
    await settle(1000);
    expect(states()[1]).toBe('b failed');
    expect(items()[1].error).toMatch(/not what was sent/);
    expect(mercy.files.has('/d/b')).toBe(false);
  });

  it('that is large leaves at once, and gets its name when both sides have counted', async () => {
    const big = file('film.mp4', data(33 << 20));
    let count!: () => void;
    const read = big.slice.bind(big);
    const wait = new Promise<void>((done) => { count = done; });
    vi.spyOn(big, 'slice').mockImplementation((from, to) => { const part = read(from, to); return to === undefined ? part : Object.assign(part, { arrayBuffer: async () => { await wait; return Blob.prototype.arrayBuffer.call(part); } }); });
    send([big]);
    await settle();
    expect(states()).toEqual(['film.mp4 checks']);                            // all of it is there, and it has no name yet
    expect([mercy.files.size, [...mercy.parts.values()][0].length]).toEqual([0, 33 << 20]);
    count();
    for (let i = 0; i < 100 && items()[0].state === 'checks'; i += 1) await settle();
    expect(states()).toEqual(['film.mp4 done']);
    expect(line.sent.map(({ offset, bytes }) => [offset, bytes])).toEqual([[0, 33 << 20], [33 << 20, 0]]);
  });

  it('is empty, and arrives too', async () => {
    send([file('empty', 0)]);
    await settle();
    expect(states()).toEqual(['empty done']);
    expect(mercy.files.get('/d/empty')).toHaveLength(0);
  });

  it('waits while the PC is locked, and goes on as soon as it is unlocked', async () => {
    links.mercy.set({ unlocked: false });
    send([file('a')]);
    await settle(60_000);
    expect(queue.get().batches[0].note).toBe('Waits until mercy is unlocked');
    links.mercy.set({ unlocked: true });
    await settle();
    expect(states()).toEqual(['a done']);
    line.breaks = [100];
    send([file('b')]);
    await settle();
    links.mercy.set({ unlocked: false });                                     // what has its address needs no unlock
    await settle(1000);
    expect(states()).toEqual(['a done', 'b done']);
  });

  it('tries less and less often while nothing gets through, and at once when the line is back', async () => {
    line.breaks = Array(50).fill(0);
    send([file('a')]);
    await settle();
    for (const pause of [1000, 2000, 4000, 8000, 16_000, 30_000, 30_000]) {
      const before = line.sent.length;
      await settle(pause - 10);
      expect(line.sent).toHaveLength(before);
      await settle(10);
      expect(line.sent).toHaveLength(before + 1);
    }
    line.breaks = [500, 0];                                                   // something came through: soon again
    await settle(30_000);
    await settle(1000);
    expect(line.sent.slice(-2)).toMatchObject([{ bytes: 500 }, { offset: 500 }]);
    online();
    await settle();
    expect(states()).toEqual(['a done']);
  });

  it('says all the time that it waits while the line is gone, not at each try that it goes on', async () => {
    line.breaks = [1000];
    send([file('a')]);
    await settle();
    line.down = true;
    const said = new Set<string>();
    const { set } = queue;
    const spy = vi.spyOn(queue, 'set').mockImplementation((next) => { set(next); said.add(states()[0]); });
    await settle(60_000);
    expect([...said]).toEqual(['a again']);
    spy.mockRestore();
    line.down = false;
    online();
    await settle();
    expect(states()).toEqual(['a done']);
  });

  it('says that it cannot be read any more, in place of trying for ever', async () => {
    const gone = file('gone');
    const unreadable = () => Promise.reject(new DOMException('gone', 'NotReadableError'));
    Object.assign(gone, { arrayBuffer: unreadable, slice: () => ({ arrayBuffer: unreadable }) });
    send([gone]);
    await settle();
    expect([states(), items()[0].error]).toEqual([['gone failed'], 'This file cannot be read any more. Choose it again.']);
    control.chooseAgain(items()[0].id, file('gone'));
    await settle();
    expect(states()).toEqual(['gone done']);
  });

  it('goes to the root service for a folder of root, counted before it leaves, and begins as another file when it was damaged', async () => {
    line.spoil = 1;
    send([file('a')], { root: true, dir: { path: '/d' } });
    await settle();
    await settle(1000);
    expect(states()).toEqual(['a done']);
    expect(mercy.of('rfiles.upload').map(({ mtime }) => mtime)).toEqual([1_700_000_000_000, 1_700_000_000_001]);
    expect(mercy.of('files.upload')).toEqual([]);
  });
});

describe('many files', () => {
  it('go two at once for each PC, in their order, and one that fails stops no other', async () => {
    mercy.refuse = (id, args) => (id === 'files.upload' && args.name === 'f07' ? new VpcError('refused', 'No permission.', { reason: 'permission' }) : null);
    send(Array.from({ length: 30 }, (_, i) => file(`f${String(i).padStart(2, '0')}`, 100 + i)));
    send([file('x'), file('y'), file('z')], { pc: 'girni' });
    for (let i = 0; i < 8; i += 1) await settle();
    expect(items().filter(({ state }) => state === 'done')).toHaveLength(32);
    expect(items().filter(({ state }) => state === 'failed').map(({ name, error }) => [name, error])).toEqual([['f07', 'No permission.']]);
    expect([mercy.files.size, girni.files.size, line.most]).toEqual([29, 3, 4]);
    expect(mercy.of('files.upload').map(({ name }) => name)).toEqual([...mercy.of('files.upload').map(({ name }) => name)].sort());
  });

  it('go one at a time while he looks at the live screen', async () => {
    replace(['mercy', 'screen']);
    send([file('a'), file('b'), file('c')]);
    for (let i = 0; i < 4; i += 1) await settle();
    expect([states(), line.most]).toEqual([['a done', 'b done', 'c done'], 1]);
  });

  it('are paused, go on and are stopped', async () => {
    let let_go!: () => void;
    line.hold = new Promise((done) => { let_go = done; });
    send([file('a'), file('b'), file('c')]);
    await settle();
    await settle(300);
    expect(items().map(({ state, sent }) => [state, sent])).toEqual([['runs', 2500], ['runs', 2500], ['waits', 0]]);
    control.pause(ids());
    await settle();
    expect(states()).toEqual(['a paused', 'b paused', 'c paused']);
    expect(line.open).toBe(0);
    line.hold = null;
    let_go();
    await settle(60_000);
    expect(states()).toEqual(['a paused', 'b paused', 'c paused']);           // nothing goes on by itself
    const [a, b] = ids();
    control.stop([b]);
    control.resume([a]);
    await settle();
    expect(states()).toEqual(['a done', 'b stopped', 'c paused']);
    expect(mercy.of('transfers.cancel')).toEqual([{ id: expect.stringMatching(/^row/) }]);        // what came of it goes from the PC too
    control.resume(ids());
    control.retry([b]);
    await settle();
    expect(states()).toEqual(['a done', 'b done', 'c done']);
  });

  it('do not overwrite anything until he says so, and are asked about once for all', async () => {
    for (const name of ['a.pdf', 'a (2).pdf', 'b.pdf', 'c.pdf']) mercy.files.set(`/d/${name}`, new Uint8Array([1]));
    send([file('a.pdf'), file('b.pdf'), file('new.pdf'), file('c.pdf')]);
    for (let i = 0; i < 3; i += 1) await settle();
    expect(states()).toEqual(['a.pdf taken', 'b.pdf taken', 'new.pdf done', 'c.pdf taken']);        // the others do not wait for his answer
    control.answer(ids()[1], 'replace', false);
    await settle();
    expect(states()).toEqual(['a.pdf taken', 'b.pdf done', 'new.pdf done', 'c.pdf taken']);
    control.answer(ids()[0], 'both', true);
    for (let i = 0; i < 3; i += 1) await settle();
    expect(states()).toEqual(['a (3).pdf done', 'b.pdf done', 'new.pdf done', 'c (2).pdf done']);
    expect(['a.pdf', 'a (2).pdf', 'c.pdf'].map((name) => mercy.files.get(`/d/${name}`)!.length)).toEqual([1, 1, 1]);
    expect(mercy.files.get('/d/b.pdf')).toHaveLength(5000);
    expect(mercy.of('files.upload').filter(({ overwrite }) => overwrite).map(({ name }) => name)).toEqual(['b.pdf']);
    send([file('a.pdf')]);
    await settle();
    control.answer(ids().at(-1)!, 'skip', true);
    await settle();
    expect(states().at(-1)).toBe('a.pdf stopped');
  });

  it('are refused before the first byte when there is no room, and go when there is', async () => {
    mercy.free = 9000;
    const batch = send([file('a'), file('b')]);
    await settle();
    expect(queue.get().batches[0]).toMatchObject({ state: 'full', note: 'Not enough room on mercy: 9.8 KB to send, 8.8 KB free.' });
    expect([states(), line.sent, mercy.of('files.upload')]).toEqual([['a waits', 'b waits'], [], []]);
    mercy.free = 11_000;
    let let_go!: () => void;
    line.hold = new Promise((done) => { let_go = done; });
    control.retryBatch(batch);
    await settle();
    send([file('c')]);                                                        // with what is under way it does not fit either
    await settle();
    expect(queue.get().batches[1].note).toMatch(/^Not enough room on mercy: 15 KB to send/);
    line.hold = null;
    let_go();
    await settle();
    expect(states()).toEqual(['a done', 'b done', 'c waits']);
  });

  it('all say it when the disk fills up on the way', async () => {
    mercy.refuse = (id, { name }) => (id === 'files.upload' && name === 'b' ? new VpcError('failed', 'The disk is full.', { reason: 'full' }) : null);
    replace(['mercy', 'screen']);
    send([file('a'), file('b'), file('c'), file('d')]);
    for (let i = 0; i < 3; i += 1) await settle();
    expect(states()).toEqual(['a done', 'b failed', 'c failed', 'd failed']);
    mercy.refuse = () => null;
    control.retry(ids());
    for (let i = 0; i < 3; i += 1) await settle();
    expect(states()).toEqual(['a done', 'b done', 'c done', 'd done']);
  });

  it('hold the page from the first to the last, also when one fails, and let it go at the end', async () => {
    const before = holds.get();
    line.breaks = [100];
    send([file('a')]);
    expect(holds.get()).toBe(before + 1);
    await settle();
    expect(holds.get()).toBe(before + 1);                                     // it waits for the line: still held
    mercy.forget();
    mercy.refuse = (id) => (id === 'files.upload' ? new VpcError('refused', 'No permission.', { reason: 'permission' }) : null);
    await settle(1000);
    await settle(3000);
    expect([states(), holds.get()]).toEqual([['a failed'], before]);
  });
});

describe('a folder', () => {
  const trip = () => pickedFolder([file('one.jpg', 10, { way: 'trip/one.jpg' }), file('two.jpg', 20, { way: 'trip/day 1/two.jpg' }), file('three.jpg', 30, { way: 'trip/day 1/late/three.jpg' }),
    file('evil', 5, { way: 'trip/../../evil' })]);

  it('arrives with its folders, each before what lies in it, and without a way out of it', async () => {
    mercy.folders.add('/d/trip');                                             // one that is there is fine
    send(trip());
    for (let i = 0; i < 3; i += 1) await settle();
    expect(mercy.of('files.mkdir').map(({ path }) => path)).toEqual(['/d/trip', '/d/trip/day 1', '/d/trip/day 1/late']);
    expect([...mercy.files.keys()].sort()).toEqual(['/d/trip/day 1/late/three.jpg', '/d/trip/day 1/two.jpg', '/d/trip/one.jpg']);
    expect(queue.get().batches[0].left).toEqual([{ name: 'trip/../../evil', why: 'its folder has no real name' }]);
    const first = mercy.asked.findIndex(({ id }) => id === 'files.upload');
    expect(mercy.asked.slice(first).some(({ id }) => id === 'files.mkdir')).toBe(false);
  });

  it('waits for a broken line, and says so when a folder cannot be made', async () => {
    let tries = 0;
    mercy.refuse = (id) => (id === 'files.mkdir' && (tries += 1) < 3 ? new VpcError('offline', '') : null);
    send(trip());
    await settle();
    expect(queue.get().batches[0].note).toBe('Waits for the line');
    for (let i = 0; i < 5; i += 1) await settle(4000);
    expect(mercy.files.size).toBe(3);
    mercy.refuse = (id) => (id === 'files.mkdir' ? new VpcError('refused', 'No permission.', { reason: 'permission' }) : null);
    send(trip());
    await settle();
    expect(items().slice(3).map(({ state, error }) => [state, error])).toEqual(Array(3).fill(['failed', 'No permission.']));
    mercy.refuse = () => null;
    mercy.files.clear();
    control.retry(ids());
    for (let i = 0; i < 3; i += 1) await settle();
    expect(mercy.files.size).toBe(3);
  });

  it('may have names that no PC takes: they are made to fit, and he sees the old one', async () => {
    send([file('a\nb\u0007.txt'), file(`${'ä'.repeat(200)}.jpeg`), file(' .. ')]);
    for (let i = 0; i < 2; i += 1) await settle();
    expect(states()).toEqual(['ab.txt done', `${'ä'.repeat(125)}.jpeg done`, ' ..  done']);
    expect(items().map(({ was }) => was?.length)).toEqual([8, 205, undefined]);
  });
});
