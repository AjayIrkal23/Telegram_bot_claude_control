import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { FakeLink } from '../../../../core/testing/fakeLink.ts';
import { VpcError } from '../../../../core/net/error.ts';
import { sumOf } from '../lib/sum.ts';
import { pickedFiles } from '../lib/tree.ts';
import { data, file, line, type Disk } from '../testing/disk.ts';
import { items, online, pcs, send, settle, states, withQueue } from '../testing/queue.ts';
import * as control from './control.ts';
import { clearQueue, onOver, queue } from './store.ts';

let mercy: Disk;
let links: Record<string, FakeLink>;
withQueue();
beforeEach(() => { ({ mercy, links } = pcs); });
const same = async (path: string, bytes: Uint8Array) => expect(await sumOf(new Blob([mercy.files.get(path)! as BlobPart]))).toBe(await sumOf(new Blob([bytes as BlobPart])));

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
  }, 20_000);                                                                 // 33 MB are hashed twice: more than 5 s on a busy PC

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

  it('that another app shared is let go when he takes it off the list, so that it is not sent again', async () => {
    const told = vi.fn();
    const end = onOver(told);
    mercy.free = 0;
    control.send(pickedFiles([file('p.jpg')]), { pc: 'mercy', dir: { path: '/d' } }, ['7']);
    await settle();
    control.dropBatch(queue.get().batches[0].id);
    mercy.free = 1e12;
    line.spoil = 9;
    control.send(pickedFiles([file('q.jpg')]), { pc: 'mercy', dir: { path: '/d' } }, ['8']);
    await settle();
    await settle(1000);
    expect(states()).toEqual(['q.jpg failed']);
    clearQueue();
    expect(told.mock.calls.map(([item]) => item.shared)).toEqual(['7', '8']);
    end();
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

  it('has its part taken from the PC when the line is back, if he stopped it while the line was broken, and not if he sends it again first', async () => {
    let away = true;
    mercy.more['transfers.cancel'] = () => { if (away) throw new VpcError('offline', ''); return true; };
    for (const again of [false, true]) {
      line.breaks = [1200, 0, 0, 0, 0, 0];
      send([file(again ? 'b' : 'a')]);
      await settle();
      const [{ id }] = items().slice(-1);
      away = true;
      const before = mercy.of('transfers.cancel').length;
      control.stop([id]);
      await settle();
      if (again) control.retry([id]);
      away = false;
      online();
      await settle(1000);
      expect(mercy.of('transfers.cancel').length - before).toBe(again ? 1 : 2);
    }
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
