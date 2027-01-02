import { beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../../../core/index.ts';
import type { FakeLink } from '../../../../core/testing/fakeLink.ts';
import { goesOf } from '../lib/goes.ts';
import { summarize } from '../lib/summary.ts';
import { file, line, type Disk } from '../testing/disk.ts';
import { ids, items, pcs, send, settle, states, withQueue } from '../testing/queue.ts';
import { AHEAD, ROOT_AHEAD } from './ahead.ts';
import * as control from './control.ts';
import { queue } from './store.ts';

let mercy: Disk;
let links: Record<string, FakeLink>;
withQueue();
beforeEach(() => { ({ mercy, links } = pcs); });

const many = (n: number, size = 10): File[] => Array.from({ length: n }, (_, i) => file(`f${String(i).padStart(4, '0')}`, size));
const lock = () => links.mercy.set({ unlocked: false });
const unlock = () => links.mercy.set({ unlocked: true });
const count = (state: string) => items().filter((item) => item.state === state).length;
const strip = () => summarize(goesOf(queue.get(), new Map(), new Set(['mercy'])), () => 0);
const really = globalThis.setTimeout;
/** Until nothing arrives any more. `settle` looks through the whole queue each time, which takes too long for thousands of files. */
const allOfIt = async () => {
  for (let quiet = 0, before = -1; quiet < 40; quiet += 1) {
    await new Promise((done) => { really(done, 1); });
    await vi.advanceTimersByTimeAsync(0);
    if (before !== mercy.files.size || line.open) { before = mercy.files.size; quiet = 0; }
  }
};

describe('the PC locks itself in the middle of a queue', () => {
  it('of twenty files: all of them go on, because their addresses were asked for when he chose them', async () => {
    let let_go!: () => void;
    line.hold = new Promise((done) => { let_go = done; });
    send(many(20));
    await settle();
    expect(mercy.of('files.upload')).toHaveLength(20);
    expect([line.open, mercy.files.size]).toEqual([2, 0]);
    lock();
    expect(strip()!.note).toMatch(/^f0000, /);                                // nothing to say about the lock
    line.hold = null;
    let_go();
    await allOfIt();
    expect([count('done'), mercy.files.size, mercy.of('files.upload').length]).toEqual([20, 20, 20]);
  });

  it('of 3,000 files, while the page still asks: what has an address goes on, the rest waits for him, and the strip says how many', async () => {
    let let_go!: () => void;
    line.hold = new Promise((done) => { let_go = done; });
    mercy.refuse = (id) => { if (id === 'files.upload' && mercy.of(id).length === 812) lock(); return null; };
    send(many(3000));
    await settle();
    const given = mercy.of('files.upload').length;
    expect(given).toBeGreaterThanOrEqual(812);
    expect(given).toBeLessThan(830);
    expect(strip()!.note).toBe(`${given} of 3,000 go on, the rest after the unlock`);
    line.hold = null;
    let_go();
    await allOfIt();
    expect(mercy.files.size).toBe(given);
    expect(strip()!.note).toMatch(/^Waits at 0 % until mercy is unlocked/);
    unlock();
    await allOfIt();
    expect([count('done'), mercy.files.size, mercy.of('files.upload').length]).toEqual([3000, 3000, 3000]);
  }, 60_000);

  it('after which the addresses that are missing are asked for at once, not when the turn of each comes', async () => {
    let let_go!: () => void;
    line.hold = new Promise((done) => { let_go = done; });
    lock();
    send(many(20));
    await settle();
    expect(mercy.of('files.upload')).toEqual([]);
    unlock();
    await settle();
    expect(mercy.of('files.upload')).toHaveLength(20);
    lock();
    line.hold = null;
    let_go();
    await allOfIt();
    expect(count('done')).toBe(20);
  });

  it('as root too: the addresses are asked for when he chooses the files, and all of them go on', async () => {
    let let_go!: () => void;
    line.hold = new Promise((done) => { let_go = done; });
    send(many(6), { root: true });
    await settle();
    expect(mercy.of('rfiles.upload')).toHaveLength(6);
    lock();
    expect(strip()!.note).toMatch(/^f0000, /);                                // nothing to say about the lock
    line.hold = null;
    let_go();
    await allOfIt();
    expect([count('done'), mercy.files.size, mercy.of('rfiles.upload').length]).toEqual([6, 6, 6]);
  });

  it('as root none gets through after a lock that somebody asked for, and all go on after the unlock', async () => {
    let let_go!: () => void;
    line.hold = new Promise((done) => { let_go = done; });
    send(many(6), { root: true });
    await settle();
    lock();
    mercy.forget();                                                           // Lock ends every address
    line.hold = null;
    let_go();
    // two at a time find their address dead and pause before they ask again: each pause starts after real work, so the
    // clock is moved step by step
    for (let i = 0; i < 12; i += 1) await settle(1000);
    expect([count('done'), count('locked') + count('waits')]).toEqual([0, 6]);
    expect(strip()!.note).toMatch(/^Waits at 0 % until mercy is unlocked/);
    unlock();
    for (let i = 0; i < 6; i += 1) await settle(1000);
    expect(count('done')).toBe(6);
  });
});

describe('a file for the root service', () => {
  it('is asked for no further ahead than vpc-root has room for', async () => {
    let let_go!: () => void;
    line.hold = new Promise((done) => { let_go = done; });
    send(many(ROOT_AHEAD + 10), { root: true });
    await settle();
    expect(ROOT_AHEAD).toBeLessThan(200);                                     // `MAX` in vpc/root/tickets.py
    expect(mercy.of('rfiles.upload')).toHaveLength(ROOT_AHEAD);
    line.hold = null;
    let_go();
    await allOfIt();
    expect(mercy.files.size).toBe(ROOT_AHEAD + 10);
  }, 60_000);

  it('takes a new address for each request, because there each is good once', async () => {
    const taken = vi.spyOn(mercy, 'take')
      .mockResolvedValueOnce({ status: 200, response: { offset: 10 } })       // all there, and not yet counted
      .mockResolvedValueOnce({ status: 200, response: { saved: '/d/f0000', checked: true } });
    send(many(1), { root: true });
    await settle();
    expect(count('done')).toBe(1);
    expect(new Set(taken.mock.calls.map(([url]) => url.split('?')[0])).size).toBe(2);
  });

  it('asks once more when vpc-root had let its address go', async () => {
    vi.spyOn(mercy, 'take').mockResolvedValueOnce({ status: 400, response: { ok: false, code: 'not_found', msg: 'That took too long. Open it again.', extra: {} } });
    send(many(1), { root: true });
    await settle();
    await settle(1000);
    expect([count('done'), mercy.of('rfiles.upload').length]).toEqual([1, 2]);
  });

  it('that he stops is deleted on the PC, when something of it is there', async () => {
    line.hold = new Promise(() => {});
    send(many(3), { root: true });
    await settle();
    control.stop(ids());
    await settle();
    expect(mercy.of('transfers.cancel')).toHaveLength(2);
  });
});

describe('the addresses that are asked for early', () => {
  it('are at most as many as the PC keeps, and the next ones follow when others are used up', async () => {
    let let_go!: () => void;
    line.hold = new Promise((done) => { let_go = done; });
    send(many(AHEAD + 40));
    await settle();
    expect(mercy.of('files.upload')).toHaveLength(AHEAD);
    line.hold = null;
    let_go();
    await allOfIt();
    expect(mercy.files.size).toBe(AHEAD + 40);
  }, 60_000);

  it('show at once which names are taken, and take no file twice', async () => {
    let let_go!: () => void;
    line.hold = new Promise((done) => { let_go = done; });
    for (const name of ['f0003', 'f0007', 'f0007 (2)']) mercy.files.set(`/d/${name}`, new Uint8Array([1]));
    send(many(10));
    await settle();
    expect(states().filter((one) => / taken$/.test(one))).toEqual(['f0003 taken', 'f0007 taken']);
    control.answer(ids()[3], 'both', true);
    await settle();
    expect(items().filter(({ address }) => address)).toHaveLength(10);
    line.hold = null;
    let_go();
    await allOfIt();
    expect(items().map(({ name }) => name).filter((name) => name.includes('('))).toEqual(['f0003 (2)', 'f0007 (3)']);
    expect(mercy.files.size).toBe(13);
  });

  it('leave a file alone that the PC does not want: it says so when its turn comes, and is asked for again when he wants that', async () => {
    let let_go!: () => void;
    line.hold = new Promise((done) => { let_go = done; });
    mercy.refuse = (id, args) => (id === 'files.upload' && args.name === 'f0004' ? new VpcError('refused', 'No permission.', { reason: 'permission' }) : null);
    send(many(6));
    await settle();
    expect(mercy.of('files.upload').filter(({ name }) => name === 'f0004')).toHaveLength(1);
    line.hold = null;
    let_go();
    await allOfIt();
    expect([count('done'), count('failed')]).toEqual([5, 1]);
    mercy.refuse = () => null;
    control.retry(ids());
    await allOfIt();
    expect(count('done')).toBe(6);
  });

  it('are not cancelled on the PC when he stops files of which nothing is there', async () => {
    line.hold = new Promise(() => {});
    send(many(10));
    await settle();
    control.stop(ids());
    await settle();
    expect(mercy.of('transfers.cancel')).toHaveLength(2);
  });
});
