import { renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError, type Pc } from '../../core/index.ts';
import { startApp } from '../../core/state/app.ts';
import { holds } from '../../core/state/hold.ts';
import { systemOf } from '../../core/system.ts';
import { many, one, pathTo, refOf, second, within } from './lib/refs.ts';
import type { Upload } from './types/files.ts';
import * as up from './upload.ts';

/** The PC: it keeps what has come, says where to go on, and gives the name only to a whole file. */
class Disk {
  parts = new Map<string, Uint8Array>();
  files = new Map<string, Uint8Array>();
  asked: any[] = [];
  refuse: VpcError | null = null;
  act = async (id: string, args: any) => {
    this.asked.push({ id, ...args });
    if (this.refuse) throw this.refuse;
    if (this.files.has(args.name) && !args.overwrite) throw new VpcError('refused', 'There is already something with that name.', { reason: 'exists' });
    const key = JSON.stringify([args.name, args.size, args.mtime]);
    if (!this.parts.has(key)) this.parts.set(key, new Uint8Array());
    return { url: `/up/${encodeURIComponent(key)}`, offset: this.parts.get(key)!.length };
  };
  take(address: string, offset: number, body: Uint8Array): { status: number; response: any } {
    const key = decodeURIComponent(new URL(address).pathname.slice(4));
    const [name, size] = JSON.parse(key);
    const have = this.parts.get(key)!;
    if (offset !== have.length) return { status: 200, response: { offset: have.length } };
    const now = new Uint8Array([...have, ...body]);
    if (now.length < size) { this.parts.set(key, now); return { status: 200, response: { offset: now.length } }; }
    this.parts.delete(key);
    this.files.set(name, now);
    return { status: 200, response: { saved: `/d/${name}` } };
  }
}
let disk: Disk;
/** After how many bytes the line breaks, one number for each request; none left: it holds. */
let breaks: number[];
let sent: { offset: number; bytes: number }[];
class FakeXhr {
  upload: { onprogress?: (event: { loaded: number }) => void } = {};
  onload?: () => void; onerror?: () => void; onabort?: () => void; onloadend?: () => void;
  status = 0; response: any = null; responseType = '';
  #address = ''; #offset = 0; #over = false;
  open(_: string, address: string) { this.#address = address; }
  setRequestHeader(_: string, value: string) { this.#offset = Number(value); }
  async send(body: Blob) {
    let data: Uint8Array;
    try { data = new Uint8Array(await body.arrayBuffer()); } catch { this.onerror?.(); this.onloadend?.(); return; }
    if (this.#over) return;
    const cut = breaks.shift();
    this.upload.onprogress?.({ loaded: Math.min(cut ?? data.length, data.length) });
    const part = cut === undefined ? data : data.slice(0, cut);
    sent.push({ offset: this.#offset, bytes: part.length });
    Object.assign(this, disk.take(this.#address, this.#offset, part));
    if (cut === undefined) this.onload?.(); else this.onerror?.();
    this.onloadend?.();
  }
  abort() { this.#over = true; this.onabort?.(); this.onloadend?.(); }
}

const list = (): Upload[] => {
  const seen = renderHook(() => up.useUploads());
  const now = seen.result.current;
  seen.unmount();
  return now;
};
const states = () => list().map(({ name, state }) => `${name} ${state}`);
const DATA = Uint8Array.from({ length: 5000 }, (_, i) => (i * 7 + (i >> 5)) & 255);
const file = (name: string, data: Uint8Array = DATA) => new File([data as BlobPart], name, { lastModified: 1_700_000_000_000 });
const send = (files: File[], more = {}) => up.send(files, { pc: 'mercy', dir: { path: '/d' }, root: false, act: disk.act, saved: () => {}, ...more });
const settle = async (ms = 0) => { await vi.advanceTimersByTimeAsync(ms); for (let i = 0; i < 20; i += 1) await vi.advanceTimersByTimeAsync(0); };
const hash = async (data: Uint8Array) => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', data as BufferSource)), (byte) => byte.toString(16)).join();

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  vi.stubGlobal('XMLHttpRequest', FakeXhr);
  [disk, breaks, sent] = [new Disk(), [], []];
  const pc = { name: 'mercy', host: 'pc.docketrun.in' } as Pc;
  startApp({ pc: 'mercy', build: 't', bot: 'b', caa: true, pcs: [pc] }, [], []);
});
afterEach(async () => {
  list().forEach(({ id }) => up.stop(id));
  up.clear();
  await settle();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('an upload', () => {
  it('goes on at the right byte after the line broke, and arrives whole', async () => {
    breaks = [1200, 0, 1800];
    const saved = vi.fn();
    send([file('film.mp4')], { saved });
    await settle();
    expect(states()).toEqual(['film.mp4 again']);
    expect(disk.files.size).toBe(0);
    for (let i = 0; i < 6; i += 1) await settle(4000);
    expect(states()).toEqual(['film.mp4 done']);
    expect(sent).toEqual([{ offset: 0, bytes: 1200 }, { offset: 1200, bytes: 0 }, { offset: 1200, bytes: 1800 }, { offset: 3000, bytes: 2000 }]);
    expect(await hash(disk.files.get('film.mp4')!)).toBe(await hash(DATA));
    expect(saved).toHaveBeenCalledOnce();
  });

  it('holds the page from the first to the last, also when one fails', async () => {
    const before = holds.get();
    breaks = [100];
    send([file('a')]);
    expect(holds.get()).toBe(before + 1);
    await settle();
    expect(holds.get()).toBe(before + 1);                                    // it waits for the line: still held
    disk.refuse = new VpcError('failed', 'The disk is full.', { reason: 'full' });
    await settle(1000);
    expect([states(), list()[0].error, holds.get()]).toEqual([['a failed'], 'The disk is full.', before]);
    disk.refuse = null;
    up.retry(list()[0].id);
    expect(holds.get()).toBe(before + 1);
    await settle();
    expect([states(), holds.get()]).toEqual([['a done'], before]);
  });

  it('overwrites nothing until he says so', async () => {
    disk.files.set('report.pdf', new Uint8Array([1]));
    disk.files.set('report (2).pdf', new Uint8Array([2]));
    send([file('report.pdf'), file('other.pdf')]);
    await settle();
    expect(states()).toEqual(['report.pdf taken', 'other.pdf done']);        // the others do not wait for his answer
    up.answer([list()[0].id], 'both');
    await settle();
    expect(states()[0]).toBe('report (2).pdf taken');
    up.answer([list()[0].id], 'both');
    await settle();
    expect(states()[0]).toBe('report (3).pdf done');
    expect([...disk.files.get('report.pdf')!]).toEqual([1]);
    send([file('report.pdf')]);
    await settle();
    up.answer([list().at(-1)!.id], 'replace');
    await settle();
    expect(disk.files.get('report.pdf')!.length).toBe(5000);
    expect(disk.asked.at(-1)).toMatchObject({ overwrite: true });
    send([file('report.pdf')]);
    await settle();
    up.answer([list().at(-1)!.id], 'skip');
    await settle();
    expect(states().at(-1)).toBe('report.pdf stopped');
  });

  it('waits while the PC is locked or away, and goes on at once when the line is back', async () => {
    disk.refuse = new VpcError('locked', 'mercy is locked.');
    send([file('a')]);
    await settle();
    expect(states()).toEqual(['a again']);
    disk.refuse = null;
    window.dispatchEvent(new Event('online'));
    await settle();
    expect(states()).toEqual(['a done']);
  });

  it('is stopped, and never comes back by itself', async () => {
    breaks = [100];
    send([file('a'), file('b')]);
    await settle();
    up.stop(list()[0].id);
    await settle(60_000);
    expect(states()).toEqual(['a stopped', 'b done']);
    up.clear();
    expect(states()).toEqual([]);
  });

  it('says that a file cannot be read any more, in place of trying for ever', async () => {
    const gone = file('gone');
    const unreadable = () => Promise.reject(new DOMException('gone', 'NotReadableError'));
    Object.assign(gone, { arrayBuffer: unreadable, slice: () => ({ arrayBuffer: unreadable }) });
    send([gone]);
    await settle();
    expect([states(), list()[0].error]).toEqual([['gone failed'], 'This file cannot be read any more. Choose it again.']);
  });

  it('goes to vpc-root for a folder of root', async () => {
    send([file('a')], { root: true, dir: { path: '/etc', b: 'L2V0Yw' } });
    await settle();
    expect(disk.asked[0]).toMatchObject({ id: 'rfiles.upload', dir_b: 'L2V0Yw', name: 'a', size: 5000, mtime: 1_700_000_000_000, overwrite: false });
    expect(disk.asked[0]).not.toHaveProperty('dir');
  });
});

describe('names that nobody can read', () => {
  const { path } = systemOf({ system: 'linux' } as Pc);
  it('go back to the PC as their bytes', () => {
    const folder = within({ path: '/home/x' }, { name: 'caf\ufffd', b: 'Y2Fm6Q' }, path);
    expect(folder).toEqual({ path: '/home/x/caf\ufffd', b: 'L2hvbWUveC9jYWbp' });
    const file_ = within(folder, { name: 'ä.txt' }, path);
    expect(atob(file_.b!.replaceAll('-', '+').replaceAll('_', '/'))).toBe('/home/x/caf\xe9/\xc3\xa4.txt');
    expect(within({ path: '/' }, { name: 'x', b: 'eA' }, path).b).toBe(btoa('/x').replace('=', ''));
    expect(one('path', folder)).toEqual({ path_b: folder.b });
    expect(many([folder, refOf('/a')])).toEqual({ items: ['/a'], items_b: [folder.b] });
    expect(many([folder])).toEqual({ items_b: [folder.b] });
    expect(pathTo('mercy', folder, true)).toEqual(['mercy', 'files', 'root', folder.path, folder.b]);
  });
  it('get a number when they are taken', () => {
    expect([second('a.tar.gz', 2), second('.env', 2), second('x', 3), second('a (2).txt', 3)]).toEqual(['a.tar (2).gz', '.env (2)', 'x (3)', 'a (3).txt']);
  });
});
