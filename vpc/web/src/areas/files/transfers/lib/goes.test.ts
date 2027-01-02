import { describe, expect, it } from 'vitest';
import type { Batch, Copy, Item, Row, Source } from '../types.ts';
import { goOfBatch, goOfCopy, shownOf } from './goes.ts';
import { summarize } from './summary.ts';
import { sizes } from './words.ts';

const dir = { path: '/home/mercy' };
const batch: Batch = { id: 1, pc: 'mercy', dir, root: false, state: 'open', note: '', left: [] };
const item = (name: string, state: Item['state'], more: Partial<Item> = {}): Item => ({
  id: name.charCodeAt(0), batch: 1, pc: 'mercy', root: false, file: new File([], name), size: 100, mtime: 0, dir, name, replace: false, state, sent: 0, error: '', ...more,
});
const source = (name: string, more: Partial<Source> = {}): Source => ({ ref: { path: `/home/mercy/${name}` }, name, size: 100, mtime: 0, dir, as: name, replace: false, ...more });
const copy = (files: Source[], more: Partial<Copy> = {}): Copy => ({
  id: 1, from: 'mercy', to: 'girni', dir, source: dir, state: 'runs', note: '', files, left: [], order: files.map((_, i) => i), row: 'r', rows: ['r'], ...more,
});
const row = (more: Partial<Row>): Row => ({ id: 'r', dir: 'down', name: 'a', folder: '/home/mercy', done: 0, state: 'running', via: 'app', started: 1, ...more });
const strip = (go: ReturnType<typeof goOfCopy>) => summarize([go], () => 0)!;

describe('what is said of files on their way names the right one', () => {
  it('the one whose name is taken, not the first of the go', () => {
    expect(strip(goOfBatch(batch, [item('a.txt', 'done'), item('b.txt', 'taken')])).note).toBe('b.txt on mercy. What should happen?');
    expect(strip(goOfCopy(copy([source('a.txt'), source('b.txt', { code: 'exists' })], { state: 'taken' }), undefined)).note).toBe('b.txt on girni. What should happen?');
  });

  it('the one that did not come through, after its reason', () => {
    expect(strip(goOfBatch(batch, [item('a.txt', 'done'), item('b.txt', 'failed', { error: 'No permission.' })]))).toMatchObject({ title: '1 file did not come through', note: 'No permission: b.txt' });
    const failed = copy([source('a.txt', { there: true }), source('b.txt', { code: 'changed' })], { state: 'failed', note: 'changed' });
    expect(strip(goOfCopy(failed, undefined)).note).toBe('It changed while it was copied: b.txt');
  });

  it('all that did not come through, also when the source gives no reason for each', () => {
    const away = copy([source('a.txt', { there: true }), source('b.txt'), source('c.txt')], { state: 'failed', note: 'away' });
    expect(strip(goOfCopy(away, undefined))).toMatchObject({ title: '2 files did not come through', note: 'girni did not answer for 10 minutes.' });
  });

  it('by the name that it gets over there', () => {
    const both = copy([source('report.pdf', { as: 'report (2).pdf' }), source('b.txt')]);
    expect(goOfCopy(both, row({ now: 'report.pdf' })).name).toBe('report (2).pdf');
  });
});

describe('how far a copy is', () => {
  const three = [source('a', { there: true }), source('b'), source('c')];

  it('does not fall when he pauses or goes on: what has come of a file stays there', () => {
    const paused = goOfCopy(copy(three, { state: 'paused', part: 40, now: 'c' }), undefined);
    expect(paused).toMatchObject({ sent: 140, over: 1, of: 3, name: 'c', note: 'Paused at 46 %' });
    expect(goOfCopy(copy(three, { state: 'reads', part: 40 }), undefined).sent).toBe(140);
    const on = (done: number) => goOfCopy(copy(three, { part: 40 }), row({ done })).sent;
    expect([on(0), on(40), on(90)]).toEqual([140, 140, 190]);
  });

  it('counts only what is copied, not what stays over there on his word', () => {
    const kept = copy([source('a', { there: true, kept: true }), source('b'), source('c')], { state: 'done' });
    expect(goOfCopy(kept, undefined)).toMatchObject({ of: 2, over: 2, size: 200, sent: 200, kept: 1 });
  });

  it('is never more than the whole', () => {
    expect(goOfCopy(copy([source('a')]), row({ done: 900 })).sent).toBe(100);
    expect(sizes(12e9, 1e9)).toBe('954 MB of 954 MB');
  });
});

it('shows of a go what moves, asks or failed, and what is over only when nothing waits any more', () => {
  const names = (...items: Item[]) => shownOf(items).map(({ name }) => name);
  expect(names(item('a', 'stopped'), item('b', 'done'), item('c', 'waits'), item('d', 'runs'))).toEqual(['d', 'c']);
  expect(names(item('a', 'stopped'), item('b', 'done'), item('d', 'runs'))).toEqual(['d', 'a', 'b']);
});
