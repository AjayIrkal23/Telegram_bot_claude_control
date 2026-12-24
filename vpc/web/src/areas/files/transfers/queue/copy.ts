import { url } from '../../../../core/index.ts';
import { itemsOf, many, one, within } from '../../lib/refs.ts';
import type { Item as Entry, Listing, Ref } from '../../types/files.ts';
import { actOn, pathsOf, reasonOf, VpcError } from '../lib/core.ts';
import { fitName } from '../lib/names.ts';
import type { Copy, Policy, Row, Source } from '../types.ts';
import { insist } from './pause.ts';
import { roomFor } from './room.ts';
import { followRows } from './rows.ts';
import { copyUnderWay, getCopy, newId, setCopy, setQueue } from './store.ts';
import { nextName } from './taken.ts';

/** `MOST` of `vpc/agent/transfercopy.py`, and how many files go into one request: their addresses stand in it. */
export const MOST = 2000;
const AT_ONCE = 64;
const SIDE_BY_SIDE = 8;

/**
 * Files and folders from one PC to another (contracts 22.6). The page reads what there is, makes the folders over there, asks the target for one address per
 * file, and gives these to the source, which sends the files itself: from then on it goes on without the page. The page never hands over an address, only the
 * name of the target and its tokens; the source puts the rest together from its own list.
 */
export function copyTo(entries: Entry[], from: string, to: string, dir: Ref): number {
  const id = newId();
  const copy: Copy = { id, from, to, dir, source: { path: pathsOf(from).folder(entries[0].ref.path) }, state: 'reads', note: '', files: [], size: 0, left: [], order: [], rows: [] };
  setQueue(({ copies }) => ({ copies: [...copies, copy] }));
  unprepared.set(id, entries);
  void prepare(id, entries);
  return id;
}

/** What he chose, as long as there is no room or a folder is missing over there: "Try again" begins with it. */
const unprepared = new Map<number, Entry[]>();

const over = (id: number) => () => !['reads', 'taken'].includes(getCopy(id)?.state ?? '');
const teller = (id: number, pc: string) => (why: 'again' | 'locked' | null) => setCopy(id, { note: why === 'locked' ? `Waits until ${pc} is unlocked` : why ? 'Waits for the line' : '' });

/** Asks in groups, so that a folder with a thousand files does not send a thousand questions at once. */
async function inGroups<T>(list: T[], work: (one_: T) => Promise<unknown>): Promise<void> {
  for (let at = 0; at < list.length; at += SIDE_BY_SIDE) await Promise.all(list.slice(at, at + SIDE_BY_SIDE).map(work));
}

async function prepare(id: number, entries: Entry[]): Promise<void> {
  const { from, to, dir } = getCopy(id)!;
  try {
    const { files, folders, left } = await read(id, entries, from, dir, to);
    if (over(id)()) return;
    const size = files.reduce((sum, file) => sum + file.size, 0);
    setCopy(id, { files, size, left });
    if (files.length + folders.length > MOST) { setCopy(id, { state: 'failed', note: `More than ${MOST} files and folders. Choose a part of them, or make a zip of the folder first.` }); return; }
    const full = await insist(to, () => roomFor({ pc: to, dir, root: false, size, batch: id }), over(id), teller(id, to));
    if (full) { setCopy(id, { state: 'full', note: full }); return; }
    for (const folder of folders) {
      await insist(to, () => actOn(to, 'files.mkdir', one('path', folder)).catch((error) => { if (reasonOf(error) !== 'exists') throw error; }), over(id), teller(id, to));
    }
    if (over(id)()) return;
    unprepared.delete(id);
    await handOver(id);
  } catch (error) { fail(id, error); }
}

function fail(id: number, error: unknown): void {
  if (getCopy(id)?.state === 'stopped') return;
  setCopy(id, { state: 'failed', note: error instanceof VpcError && error.msg ? error.msg : 'The line broke before all of it was handed over.' });
}

/** Everything that lies in the folders, page by page. A link is left out and named: what it leads to may lie anywhere. */
async function read(id: number, entries: Entry[], from: string, dir: Ref, to: string): Promise<{ files: Source[]; folders: Ref[]; left: Copy['left'] }> {
  const [files, folders, left]: [Source[], Ref[], Copy['left']] = [[], [], []];
  const [here, there] = [pathsOf(from), pathsOf(to)];
  const walk = async (list: Entry[], into: Ref): Promise<void> => {
    for (const { ref, name, type, size, mtime } of list) {
      if (over(id)() || files.length + folders.length > MOST) return;
      const as = fitName(name, there);
      if (type === 'file') files.push({ ref, name, size, mtime: Math.max(0, Math.round(mtime * 1000)), dir: into, as, replace: false });
      else if (type === 'dir') {
        const inside = within(into, { name: as }, there);
        folders.push(inside);
        for (let page = 0, total = 1; page * 200 < total && files.length + folders.length <= MOST; page += 1) {
          const listing: Listing | null = await insist(from, () => actOn(from, 'files.list', { ...one('path', ref), hidden: true, sort: 'name', desc: false, page }), over(id), teller(id, from));
          if (!listing) return;
          total = listing.total;
          await walk(itemsOf(listing, here), inside);
        }
      } else left.push({ name: ref.path, why: type === 'link' ? 'a link is not followed' : 'it is no file' });
    }
  };
  await walk(entries, dir);
  return { files, folders, left };
}

/** An address for each file that is not there yet, then all of them to the source. A name that is taken over there is asked about once, before anything leaves. */
async function handOver(id: number): Promise<void> {
  const { from, to, files } = getCopy(id)!;
  const up = new Map<Source, string>();
  const ask = async (file: Source): Promise<void> => {
    const policy = getCopy(id)?.policy;
    if (file.there || over(id)()) return;
    try {
      const answer = await insist(to, () => actOn(to, 'files.upload', { ...one('dir', file.dir), name: file.as, size: file.size, mtime: file.mtime, overwrite: file.replace }), over(id), teller(id, to));
      if (answer) up.set(file, String(answer.url).replace(/^\/up\//, ''));
      delete file.code;
    } catch (error) {
      if (reasonOf(error) !== 'exists') throw error;
      if (!policy) { file.code = 'exists'; return; }
      decideFor(file, policy);
      if (!file.there) await ask(file);
    }
  };
  await inGroups(files, ask);
  if (over(id)()) return;
  if (files.some(({ code }) => code === 'exists')) { setCopy(id, { state: 'taken', files: [...files] }); return; }
  const going = files.filter((file) => up.has(file));
  if (!going.length) { setCopy(id, { state: 'done', files: [...files], note: files.length ? 'Nothing had to be copied.' : '' }); return; }
  // The PC takes the plain names of a request first, then those that are no text.
  const order = [...going.filter(({ ref }) => !ref.b), ...going.filter(({ ref }) => ref.b)];
  const all = order.reduce((sum, { size }) => sum + size, 0);
  // The page chooses the number of the copy: when an answer gets lost it asks again with the same one, and no second copy begins.
  const row = Array.from(crypto.getRandomValues(new Uint8Array(6)), (byte) => byte.toString(16).padStart(2, '0')).join('');
  setCopy(id, { row, rows: [...getCopy(id)!.rows, row], order: order.map((file) => files.indexOf(file)) });
  for (let at = 0; at < order.length; at += AT_ONCE) {
    const some = order.slice(at, at + AT_ONCE);
    let tries = 0;
    const answer = await insist(from, async () => {
      tries += 1;
      const { url: path } = await actOn(from, 'files.download', many(some.map(({ ref }) => ref)));
      const query = new URLSearchParams({ to, copy: row, up: some.map((file) => up.get(file)).join('.'), of: String(order.length), at: String(at), all: String(all) });
      return tellSource(`${url(from, path)}?${query}`).catch((error) => { if (tries > 1 && reasonOf(error) === 'not_found') return true; throw error; });
    }, over(id), teller(id, from));
    if (!answer) return;
  }
  setCopy(id, { state: 'runs', files: [...files] });
  watchCopy(id);
}

async function tellSource(address: string): Promise<true> {
  let answer: Response;
  try { answer = await fetch(address, { cache: 'no-store', redirect: 'error' }); } catch { throw new VpcError('offline', ''); }
  const said = await answer.json().catch(() => null);
  if (answer.ok && said?.id) return true;
  throw new VpcError(said?.code ?? 'failed', said?.msg ?? '', said?.extra ?? {});
}

function decideFor(file: Source, policy: Policy): void {
  delete file.code;
  if (policy === 'both') file.as = nextName(file.as);
  else if (policy === 'replace') file.replace = true;
  else file.there = true;                   // his word: it stays as it is over there
}

/** After "Keep both", "Replace" or "Skip". */
export function answerCopy(id: number, policy: Policy): void {
  const copy = getCopy(id);
  if (copy?.state !== 'taken') return;
  copy.files.filter(({ code }) => code === 'exists').forEach((file) => decideFor(file, policy));
  setCopy(id, { state: 'reads', policy });
  void handOver(id).catch((error) => fail(id, error));
}

/** The source ends it; what the target has of the file that was on its way goes too. */
export function stopCopy(id: number): void {
  const copy = getCopy(id);
  if (!copy || !copyUnderWay(copy)) return;
  setCopy(id, { state: 'stopped', note: '' });
  copy.rows.forEach((row) => endRow(copy, row));
}
const endRow = ({ from, to }: Copy, row: string): void => {
  void actOn(from, 'transfers.cancel', { id: row }).catch(() => {}).then(() => actOn(to, 'transfers.cancel', { id: row })).catch(() => {});
};

/** Pausing ends it on the PCs; what has come of a file stays there, and going on begins with it. */
export function pauseCopy(id: number, row: Row | undefined): void {
  const copy = getCopy(id);
  if (copy?.state !== 'runs') return;
  take(copy, row);
  setCopy(id, { state: 'paused' });
  void actOn(copy.from, 'transfers.cancel', { id: copy.row }).catch(() => {});
}
/** After a pause or a failure: only what is not there yet. */
export function resumeCopy(id: number, row?: Row): void {
  const copy = getCopy(id);
  if (!copy || copy.state === 'runs' || copy.state === 'done') return;
  if (copy.row && row) take(copy, row);
  setCopy(id, { state: 'reads', note: '', row: undefined, order: [] });
  const entries = unprepared.get(id);
  void (entries ? prepare(id, entries) : handOver(id).catch((error) => fail(id, error)));
}

/** The PC says with one bit for each file which of them are there. */
function take({ files, order }: Copy, row: Row | undefined): void {
  const over_ = BigInt(`0x${row?.over || 0}`);
  order.forEach((index, n) => { if ((over_ >> BigInt(n)) & 1n) files[index].there = true; });
}

/** When the row of the source has ended, so has the copy. One that is not in its list any more was cleared away on another device: it was over by then. */
function watchCopy(id: number): void {
  const { from, row: number } = getCopy(id)!;
  let seen = false;
  const end = followRows(from, (rows) => {
    const copy = getCopy(id);
    const row = rows.find((one_) => one_.id === number);
    if (row) seen = true;
    if (copy?.state !== 'runs' || copy.row !== number) { end(); return; }
    if (row?.state === 'running' || !(row || seen)) return;
    end();
    if (!row) { setCopy(id, { state: 'failed', note: 'unknown' }); return; }
    take(copy, row);
    row.left?.forEach(([n, code]) => { const file = copy.files[copy.order[n]]; if (file) file.code = code; });
    setCopy(id, { state: row.state === 'done' ? 'done' : row.state === 'cancelled' ? 'stopped' : 'failed', note: row.code ?? '', files: [...copy.files] });
    copied.forEach((tell) => tell(copy));
  });
}

const copied = new Set<(copy: Copy) => void>();
/** Called when a copy has ended, to read the folder again into which it went. */
export const onCopied = (listener: (copy: Copy) => void): (() => void) => { copied.add(listener); return () => { copied.delete(listener); }; };
