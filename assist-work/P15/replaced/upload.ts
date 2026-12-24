import { useSyncExternalStore } from 'react';
import { holdPage, url, VpcError } from '../../core/index.ts';
import { one, second } from './lib/refs.ts';
import type { Ref, Upload } from './types/files.ts';

/**
 * Files on their way to a PC. The only place of the app where a file goes in (package P15 puts its queue here). One after the other for each PC; it goes on when
 * he opens another page. After a lost connection the PC says how many bytes it has, and the rest follows from there: the file gets its name only when all are there.
 */
type Act = (id: string, args: object, opts: { quiet: true }) => Promise<any>;

const WAIT = 1000;
const LONGEST = 30_000;

let count = 0;
let all: Upload[] = [];
const listeners = new Set<() => void>();
const acts = new Map<number, Act>();
const requests = new Map<number, XMLHttpRequest>();
const busy = new Set<string>();
const wakers = new Set<() => void>();
let release: (() => void) | null = null;

const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
export const useUploads = (): Upload[] => useSyncExternalStore(subscribe, () => all);

const runs = ({ state }: Upload): boolean => state === 'waits' || state === 'runs' || state === 'again';
function tell(): void {
  // As long as one is under way no new version is offered, and closing the page asks first.
  const some = all.some(runs);
  if (some && !release) release = holdPage();
  else if (!some && release) { release(); release = null; }
  listeners.forEach((listener) => listener());
}
function change(id: number, patch: Partial<Upload>): void {
  all = all.map((upload) => (upload.id === id ? { ...upload, ...patch } : upload));
  tell();
}
const get = (id: number): Upload | undefined => all.find((upload) => upload.id === id);

/** `saved`: called with each file that has arrived, to read the folder again. */
export function send(files: File[], to: { pc: string; dir: Ref; root: boolean; act: Act; saved: () => void }): void {
  const added = files.map((file): Upload => ({
    id: (count += 1), pc: to.pc, file, name: file.name, dir: to.dir, root: to.root, replace: false, state: 'waits', sent: 0, error: '',
  }));
  added.forEach(({ id }) => { acts.set(id, to.act); saved.set(id, to.saved); });
  all = [...all, ...added];
  tell();
  void work(to.pc);
}
const saved = new Map<number, () => void>();

/** What to do about a file whose name is taken. "Keep both" is never a loss, so the page offers it first. */
export function answer(ids: number[], how: 'both' | 'replace' | 'skip'): void {
  const pcs = new Set<string>();
  for (const id of ids) {
    const upload = get(id);
    if (upload?.state !== 'taken') continue;
    pcs.add(upload.pc);
    if (how === 'skip') change(id, { state: 'stopped' });
    else if (how === 'replace') change(id, { state: 'waits', replace: true });
    else change(id, { state: 'waits', name: second(upload.name, Number(/ \((\d+)\)(\.[^.]*)?$/.exec(upload.name)?.[1] ?? 1) + 1) });
  }
  pcs.forEach((pc) => void work(pc));
}

/** Stops it. What has arrived stays on the PC for a day, and sending the same file again goes on there. */
export function stop(id: number): void {
  change(id, { state: 'stopped' });
  requests.get(id)?.abort();
  wake();
}
export function retry(id: number): void { change(id, { state: 'waits', error: '' }); void work(get(id)!.pc); }
export function clear(): void { all = all.filter(runs); tell(); }

/** At once instead of after the pause: the line is back, or he is. */
export const wake = (): void => { wakers.forEach((go) => go()); };
window.addEventListener('online', wake);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') wake(); });

const pause = (ms: number): Promise<void> => new Promise((done) => {
  const go = () => { clearTimeout(timer); wakers.delete(go); done(); };
  const timer = window.setTimeout(go, ms);
  wakers.add(go);
});

async function work(pc: string): Promise<void> {
  if (busy.has(pc)) return;
  busy.add(pc);
  try {
    for (let next = first(pc); next; next = first(pc)) await deliver(next.id);
  } finally { busy.delete(pc); }
}
const first = (pc: string): Upload | undefined => all.find((upload) => upload.pc === pc && upload.state === 'waits');

/** Asks where to go on, sends the rest, and does that again until the file is whole or somebody has to decide. */
async function deliver(id: number): Promise<void> {
  let wait = WAIT;
  for (;;) {
    const now = get(id);
    if (!now || !runs(now)) return;
    change(id, { state: 'runs' });
    try {
      const { file, name, dir, root, replace } = now;
      const { url: path, offset } = await acts.get(id)!(root ? 'rfiles.upload' : 'files.upload', {
        ...one('dir', dir), name, size: file.size, mtime: Math.max(0, Math.round(file.lastModified)), overwrite: replace,
      }, { quiet: true });
      if (get(id)?.state !== 'runs') return;
      change(id, { sent: offset });
      const came = await put(id, url(now.pc, path), file, offset);
      if (came.saved) {
        change(id, { state: 'done', sent: file.size });
        saved.get(id)?.();
        return;
      }
      if (came.offset > offset) wait = WAIT;                 // something arrived: no reason to wait longer
    } catch (failed) {
      const { code, msg, extra } = failed instanceof VpcError ? failed : { code: '', msg: '', extra: {} as Record<string, unknown> };
      if (get(id)?.state !== 'runs') return;
      if (extra.reason === 'exists') { change(id, { state: 'taken' }); return; }
      // What the PC refuses it refuses again. A lost line, a locked PC and one that is busy are over some time.
      if (code && !['offline', 'timeout', 'locked', 'busy'].includes(code)) { change(id, { state: 'failed', error: msg }); return; }
      // A file that was changed or taken away looks like a broken line, and would be tried for ever.
      if (!code && !await readable(now.file)) { change(id, { state: 'failed', error: 'This file cannot be read any more. Choose it again.' }); return; }
    }
    if (get(id)?.state !== 'runs') return;
    change(id, { state: 'again' });
    await pause(wait);
    wait = Math.min(wait * 2, LONGEST);
  }
}

const readable = (file: File): Promise<boolean> => file.slice(0, 1).arrayBuffer().then(() => true, () => false);

/** XMLHttpRequest, because `fetch` says nothing about how far a body is. */
function put(id: number, address: string, file: File, offset: number): Promise<{ saved?: string; offset: number }> {
  return new Promise((done, fail) => {
    const request = new XMLHttpRequest();
    const broken = () => fail(new Error('the line broke'));
    requests.set(id, request);
    request.open('PUT', address);
    request.setRequestHeader('X-Offset', String(offset));
    request.responseType = 'json';
    request.upload.onprogress = ({ loaded }) => change(id, { sent: offset + loaded });
    request.onload = () => {
      const { response, status } = request;
      if (status === 200 && response) done({ offset, ...response });
      else if (response?.code) fail(new VpcError(response.code, response.msg, response.extra ?? {}));
      else broken();
    };
    request.onerror = request.onabort = request.ontimeout = broken;
    request.onloadend = () => requests.delete(id);
    request.send(offset ? file.slice(offset) : file);
  });
}
