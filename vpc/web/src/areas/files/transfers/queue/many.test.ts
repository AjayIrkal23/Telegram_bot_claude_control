import { beforeEach, describe, expect, it } from 'vitest';
import { VpcError } from '../../../../core/index.ts';
import { holds } from '../../../../core/state/hold.ts';
import { replace } from '../../../../core/state/nav.ts';
import { pickedFolder } from '../lib/tree.ts';
import { file, line, type Disk } from '../testing/disk.ts';
import { ids, items, pcs, send, settle, states, withQueue } from '../testing/queue.ts';
import * as control from './control.ts';
import { queue } from './store.ts';

let mercy: Disk;
let girni: Disk;
withQueue();
beforeEach(() => { ({ mercy, girni } = pcs); });

describe('many files', () => {
  it('go two at once for each PC, in their order, and one that fails stops no other', async () => {
    mercy.refuse = (id, args) => (id === 'files.upload' && args.name === 'f07' ? new VpcError('refused', 'No permission.', { reason: 'permission' }) : null);
    send(Array.from({ length: 30 }, (_, i) => file(`f${String(i).padStart(2, '0')}`, 100 + i)));
    send([file('x'), file('y'), file('z')], { pc: 'girni' });
    for (let i = 0; i < 8; i += 1) await settle();
    expect(items().filter(({ state }) => state === 'done')).toHaveLength(32);
    expect(items().filter(({ state }) => state === 'failed').map(({ name, error }) => [name, error])).toEqual([['f07', 'No permission.']]);
    expect([mercy.files.size, girni.files.size, line.most]).toEqual([29, 3, 4]);
    const sizes = line.sent.map(({ bytes }) => bytes).filter((bytes) => bytes < 200);             // each on mercy has a size of its own
    expect(sizes).toEqual([...sizes].sort((a, b) => a - b));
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
