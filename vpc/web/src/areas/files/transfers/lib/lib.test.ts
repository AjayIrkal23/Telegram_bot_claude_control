import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Pc } from '../../../../core/index.ts';
import { systemOf } from '../../../../core/system.ts';
import { whenOf } from '../../lib/words.ts';
import type { Item, Row } from '../types.ts';
import { stayAwake } from './device.ts';
import { pastOf, wayOf } from './earlier.ts';
import { fitName, rowOf } from './names.ts';
import { rateOf } from './rate.ts';
import { BLOCK, sumOf } from './sum.ts';
import { pickedFolder } from './tree.ts';
import { says, timeLeft } from './words.ts';

describe('the checksum', () => {
  it('is the one of the PC', async () => {
    // The same bytes and the same result stand in vpc/tests/test_transfer_sum.py.
    expect(await sumOf(new Blob(['assist'.repeat(1_000_000)]))).toBe('111434f5f0743fb73e1e59bebfb64b9cdf2ff43c542703d2d26ab14d09d2a146');
    expect(await sumOf(new Blob([]))).toBe('e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855');
  });

  it('never has more than one block of one file in the memory', async () => {
    let [now, most, asked] = [0, 0, 0];
    const large = { size: 30 * BLOCK, slice: (from: number, to: number) => {
      asked = Math.max(asked, to - from);
      return { arrayBuffer: async () => { now += 1; most = Math.max(most, now); await Promise.resolve(); now -= 1; return new ArrayBuffer(8); } };
    } } as unknown as Blob;
    await Promise.all([sumOf(large), sumOf(large), sumOf(large)]);
    expect([most, asked]).toEqual([1, BLOCK]);
  });

  it('ends when nobody wants it any more, and lets the next one go on', async () => {
    const cut = new AbortController();
    const first = sumOf(new Blob(['x'.repeat(100)]), cut.signal);
    cut.abort();
    await expect(first).rejects.toThrow();
    await expect(sumOf(new Blob([]))).resolves.toMatch(/^e3b0/);
  });
});

describe('names', () => {
  const [linux, windows] = (['linux', 'windows'] as const).map((system) => systemOf({ system } as Pc).path);
  it('stay letter by letter when the PC takes them', () => {
    for (const name of ['a b.txt', '-rf *', '☂ "q" \'x\'.bin', '.env', 'ä'.repeat(127), ' x ', 'a%2Fb?.txt', '<img src=x onerror=alert(1)>']) expect(fitName(name, linux)).toBe(name);
  });
  it('are made to fit when it does not', () => {
    expect(fitName('a\r\nb\u0000.txt', linux)).toBe('ab.txt');
    expect(fitName('\n', linux)).toBe('_file');
    expect(new TextEncoder().encode(fitName(`${'☂'.repeat(100)}.jpeg`, linux)).length).toBeLessThanOrEqual(255);
    expect(fitName(`${'☂'.repeat(100)}.jpeg`, linux)).toMatch(/☂\.jpeg$/);
    expect([fitName('a:b?.txt', windows), fitName('con', windows), fitName('x. ', windows)]).toEqual(['a_b_.txt', '_con', 'x']);
  });
  it('give the row that the PC gives', async () => {
    // From id_of() of vpc/agent/transferbook.py.
    expect(await rowOf('/home/mercy/Ünï', 'film ☂.mp4', 5000, 1_700_000_000_000)).toBe('80b21d96a813');
    expect(await rowOf('/d', 'x', 0, 0)).toBe('cbe6f003ab70');
  });
});

it('reads the folders of a chosen folder, each once and before what lies in it', () => {
  const at = (way: string) => Object.defineProperty(new File([], way.split('/').at(-1)!), 'webkitRelativePath', { value: way });
  const { files, folders, left } = pickedFolder([at('t/a'), at('t/x/y/b'), at('t/x/c'), at('t/./d'), new File([], 'plain')]);
  expect(folders).toEqual([['t'], ['t', 'x'], ['t', 'x', 'y']]);
  expect(files.map(({ file, folders: way }) => [...way, file.name].join('/'))).toEqual(['t/a', 't/x/y/b', 't/x/c', 'plain']);
  expect(left.map(({ name }) => name)).toEqual(['t/./d']);
});

it('say of a file when it was changed, short enough for a column', () => {
  const now = new Date(2026, 11, 23, 14, 5);
  const at = (...when: [number, number, number, number, number]) => whenOf(new Date(...when).getTime() / 1000, now);
  expect([at(2026, 11, 23, 9, 7), at(2026, 11, 22, 23, 59), at(2026, 8, 1, 0, 0), at(2026, 1, 1, 0, 0), at(2025, 11, 23, 14, 5)]).toEqual(['09:07', '22 Dec', '1 Sep', '2026', '2025']);
});

describe('words', () => {
  it('say how long it takes only when somebody can know it', () => {
    expect([timeLeft(100, 0), timeLeft(0, 5), timeLeft(50, 10), timeLeft(300, 10), timeLeft(1000, 10), timeLeft(100_000, 10)]).toEqual(['', '', 'a few seconds left', 'under a minute left', '2 min left', '2 h 47 min left']);
  });
  it('smooth the speed, and begin anew after a pause', () => {
    expect([rateOf('a', 0, 0), rateOf('a', 1000, 1000), rateOf('a', 1100, 1300), rateOf('a', 5000, 2000)]).toEqual([0, 1000, 1000, 1000 * 0.7 + 4000 * 0.3]);
    expect(rateOf('a', 9000, 60_000)).toBe(0);
    expect(rateOf('a', 10, 61_000)).toBe(0);
  });
  it('do not call something whole that nobody could compare', () => {
    const item = { state: 'done', size: 2048, sent: 2048, pc: 'mercy', error: '' } as Item;
    expect([says(item, 0), says({ ...item, checked: false }, 0)]).toEqual(['2.0 KB', '2.0 KB, saved, but it could not be compared']);
  });
});

it('puts together what came through together, and never a failure', () => {
  const old = (id: string, ended: number, more: Partial<Row> = {}): { pc: string; row: Row } => ({ pc: 'mercy', row: { id, dir: 'up', name: id, folder: '/d', size: 10, done: 10, state: 'done', via: 'app', started: ended, ended, ...more } });
  const past = pastOf([old('a', 100), old('b', 200), old('c', 300, { state: 'failed', code: 'full' }), old('d', 400, { via: 'chat' }), old('e', 5000), old('f', 150, { folder: '/other' })]);
  expect(past.map(({ row, n, bytes }) => [row.id, n, bytes])).toEqual([['e', 1, 10], ['d', 1, 10], ['c', 1, 10], ['b', 2, 20], ['f', 1, 10]]);
  expect([old('a', 1), old('a', 1, { dir: 'down' }), old('a', 1, { via: 'chat' }), old('a', 1, { via: 'chat', dir: 'down' }), old('a', 1, { dir: 'down', peer: 'girni' }), old('a', 1, { peer: 'girni' })].map(wayOf))
    .toEqual(['to mercy', 'from mercy', 'from the chat to mercy', 'from mercy to the chat', 'mercy to girni', 'girni to mercy']);
});

describe('the screen', () => {
  afterEach(() => vi.unstubAllGlobals());
  it('is kept on once, let go once, and asked for anew after the browser took its word back', async () => {
    const [release, told]: [ReturnType<typeof vi.fn>, (() => void)[]] = [vi.fn(async () => {}), []];
    const request = vi.fn(async () => ({ release, addEventListener: (_: string, tell: () => void) => told.push(tell) }));
    vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { wakeLock: { request } }));
    stayAwake(false);
    stayAwake(true);
    stayAwake(true);
    await Promise.resolve();
    expect(request).toHaveBeenCalledOnce();
    await vi.waitFor(() => expect(told).toHaveLength(1));
    told[0]();                                                                // the page was hidden
    stayAwake(true);
    expect(request).toHaveBeenCalledTimes(2);
    stayAwake(false);
    await vi.waitFor(() => expect(release).toHaveBeenCalledOnce());
  });
});
