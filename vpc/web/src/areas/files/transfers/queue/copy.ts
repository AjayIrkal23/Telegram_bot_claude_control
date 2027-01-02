import { url } from '../../../../core/index.ts';
import { itemsOf, many, one, within } from '../../lib/refs.ts';
import type { Item as Entry, Listing, Ref } from '../../types/files.ts';
import { actOn, pathsOf, reasonOf, VpcError } from '../lib/core.ts';
import { fitName } from '../lib/names.ts';
import type { Copy, Policy, Row, Source } from '../types.ts';
import { insist } from './pause.ts';
import { roomFor } from './room.ts';
import { followRows } from './rows.ts';
import { decideFor, take } from './sources.ts';
import { copyUnderWay, getCopy, newId, setCopy, setQueue } from './store.ts';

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
  const copy: Copy = { id, from, to, dir, source: { path: pathsOf(from).folder(entries[0].ref.path) }, state: 'reads', note: '', files: [], left: [], order: [], rows: [] };
  setQueue(({ copies }) => ({ copies: [...copies, copy] }));
  unprepared.set(id, entries);
  void prepare(id, entries, begin(id));
  return id;
}

/** What he chose, as long as there is no room or a folder is missing over there: "Try again" begins with it. */
const unprepared = new Map<number, Entry[]>();

/** Each run of a copy has its number: "Try again" after "Stop" begins one while the one before may still wait for an answer. A run that is over writes nothing. */
const runs = new Map<number, number>();
type Over = () => boolean;
function begin(id: number): Over {
  const run = (runs.get(id) ?? 0) + 1;
  runs.set(id, run);
  return () => runs.get(id) !== run || !['reads', 'taken'].includes(getCopy(id)?.state ?? '');
}
const teller = (id: number, pc: string, over: Over) => (why: 'again' | 'locked' | null) => { if (!over()) setCopy(id, { note: why === 'locked' ? `Waits until ${pc} is unlocked` : why ? 'Waits for the line' : '' }); };

/** Asks in groups, so that a folder with a thousand files does not send a thousand questions at once. */
async function inGroups<T>(list: T[], work: (one_: T) => Promise<unknown>): Promise<void> {
  for (let at = 0; at < list.length; at += SIDE_BY_SIDE) await Promise.all(list.slice(at, at + SIDE_BY_SIDE).map(work));
}

async function prepare(id: number, entries: Entry[], over: Over): Promise<void> {
  const { from, to, dir } = getCopy(id)!;
  try {
    const { files, folders, left } = await read(id, entries, from, dir, to, over);
    if (over()) return;
    const size = files.reduce((sum, file) => sum + file.size, 0);
    setCopy(id, { files, left });
    if (files.length + folders.length > MOST) { setCopy(id, { state: 'failed', note: `More than ${MOST} files and folders. Choose a part of them, or make a zip of the folder first.` }); return; }
    const full = await insist(to, () => roomFor({ pc: to, dir, root: false, size, batch: id }), over, teller(id, to, over));
    if (over()) return;
    if (full) { setCopy(id, { state: 'full', note: full }); return; }
    for (const folder of folders) {
      await insist(to, () => actOn(to, 'files.mkdir', one('path', folder)).catch((error) => { if (reasonOf(error) !== 'exists') throw error; }), over, teller(id, to, over));
    }
    if (over()) return;
    unprepared.delete(id);
    await handOver(id, over);
  } catch (error) { fail(id, over, error); }
}

function fail(id: number, over: Over, error: unknown): void {
  if (over()) return;                       // stopped, or a newer run: this one does not say "failed" either
  setCopy(id, { state: 'failed', note: error instanceof VpcError && error.msg ? error.msg : 'The line broke before all of it was handed over.' });
}

/** Everything that lies in the folders, page by page. A link is left out and named: what it leads to may lie anywhere. */
async function read(id: number, entries: Entry[], from: string, dir: Ref, to: string, over: Over): Promise<{ files: Source[]; folders: Ref[]; left: Copy['left'] }> {
  const [files, folders, left]: [Source[], Ref[], Copy['left']] = [[], [], []];
  const [here, there] = [pathsOf(from), pathsOf(to)];
  const walk = async (list: Entry[], into: Ref): Promise<void> => {
    for (const { ref, name, type, size, mtime } of list) {
      if (over() || files.length + folders.length > MOST) return;
      const as = fitName(name, there);
      if (type === 'file') files.push({ ref, name, size, mtime: Math.max(0, Math.round(mtime * 1000)), dir: into, as, replace: false });
      else if (type === 'dir') {
        const inside = within(into, { name: as }, there);
        folders.push(inside);
        for (let page = 0, total = 1; page * 200 < total && files.length + folders.length <= MOST; page += 1) {
          const listing: Listing | null = await insist(from, () => actOn(from, 'files.list', { ...one('path', ref), hidden: true, sort: 'name', desc: false, page }), over, teller(id, from, over));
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
async function handOver(id: number, over: Over): Promise<void> {
  const { from, to, files } = getCopy(id)!;
  const up = new Map<Source, string>();
  const ask = async (file: Source): Promise<void> => {
    const policy = getCopy(id)?.policy;
    if (file.there || over()) return;
    try {
      const answer = await insist(to, () => actOn(to, 'files.upload', { ...one('dir', file.dir), name: file.as, size: file.size, mtime: file.mtime, overwrite: file.replace }), over, teller(id, to, over));
      if (over()) return;                   // the files are those of the newer run too
      if (answer) up.set(file, String(answer.url).replace(/^\/up\//, ''));
      delete file.code;
    } catch (error) {
      if (over()) return;
      if (reasonOf(error) !== 'exists') throw error;
      if (!policy) { file.code = 'exists'; return; }
      decideFor(file, policy, files);
      if (!file.there) await ask(file);
    }
  };
  await inGroups(files, ask);
  if (over()) return;
  if (files.some(({ code }) => code === 'exists')) { setCopy(id, { state: 'taken', files: [...files] }); return; }
  const going = files.filter((file) => up.has(file));
  if (!going.length) { setCopy(id, { state: 'done', files: [...files], note: '' }); return; }
  // The PC takes the plain names of a request first, then those that are no text.
  const order = [...going.filter(({ ref }) => !ref.b), ...going.filter(({ ref }) => ref.b)];
  const all = order.reduce((sum, { size }) => sum + size, 0);
  // The page chooses the number of the copy: when an answer gets lost it asks again with the same one, and no second copy begins.
  const row = Array.from(crypto.getRandomValues(new Uint8Array(6)), (byte) => byte.toString(16).padStart(2, '0')).join('');
  setCopy(id, { row, rows: [...getCopy(id)!.rows, row], order: order.map((file) => files.indexOf(file)) });
  for (let at = 0; at < order.length; at += AT_ONCE) {
    const some = order.slice(at, at + AT_ONCE);
    let [tries, asked] = [0, false];
    const answer = await insist(from, async () => {
      tries += 1;
      const { url: path } = await actOn(from, 'files.download', many(some.map(({ ref }) => ref)));
      if (over()) return null;              // stopped while the address was on its way: the source is told nothing
      const query = new URLSearchParams({ to, copy: row, up: some.map((file) => up.get(file)).join('.'), of: String(order.length), at: String(at), all: String(all) });
      asked = true;
      return tellSource(`${url(from, path)}?${query}`).catch((error) => { if (tries > 1 && reasonOf(error) === 'not_found') return true; throw error; });
    }, over, teller(id, from, over));
    // Stopped while the source was being told, answered or not: the stop may have come there before the copy did, so it is told once more.
    if (!answer || over()) { if (asked) endRow({ id, from, to }, row); return; }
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

/** After "Keep both", "Replace" or "Skip". */
export function answerCopy(id: number, policy: Policy): void {
  const copy = getCopy(id);
  if (copy?.state !== 'taken') return;
  copy.files.filter(({ code }) => code === 'exists').forEach((file) => decideFor(file, policy, copy.files));
  setCopy(id, { state: 'reads', policy });
  const over = begin(id);
  void handOver(id, over).catch((error) => fail(id, over, error));
}

type Why = 'again' | 'locked' | null;
/** Tells a PC to end a row, as often as it takes: with a broken line it would else go on by itself. Done when the PC has it, or says no. */
const endOn = (pc: string, row: string, tell: (why: Why) => void = () => {}): Promise<unknown> =>
  insist(pc, () => actOn(pc, 'transfers.cancel', { id: row }), () => false, tell).catch(() => tell(null));

/** While the source has not heard of it, the copy goes on there: the card says that instead of "Stopped" or "Paused". */
const unheard = (id: number, pc: string, word: string) => (why: Why) => {
  if (['stopped', 'paused'].includes(getCopy(id)?.state ?? '')) setCopy(id, { unheard: why ? `${word} when ${pc} ${why === 'locked' ? 'is unlocked' : 'answers'}` : '' });
};

/** The source ends it; what the target has of the file that was on its way goes too. */
export function stopCopy(id: number): void {
  const copy = getCopy(id);
  if (!copy || !copyUnderWay(copy)) return;
  setCopy(id, { state: 'stopped', note: '', unheard: '', part: 0 });
  copy.rows.forEach((row) => endRow(copy, row));
}
const endRow = ({ id, from, to }: Pick<Copy, 'id' | 'from' | 'to'>, row: string): void => {
  let there: Promise<unknown> | undefined;
  const target = () => { there ??= endOn(to, row); };
  const say = unheard(id, from, 'Stops');
  // With the source away the target is told at once: it takes nothing more then.
  void endOn(from, row, (why) => { say(why); if (why) target(); }).then(target);
};

/** Pausing ends it on the PCs; what has come of a file stays there, and going on begins with it. */
export function pauseCopy(id: number, row: Row | undefined): void {
  const copy = getCopy(id);
  if (copy?.state !== 'runs') return;
  setCopy(id, { state: 'paused', unheard: '', part: take(copy, row, Math.max(row?.done ?? 0, copy.part ?? 0)), now: row?.now ?? copy.now });
  void endOn(copy.from, copy.row!, unheard(id, copy.from, 'Pauses'));
}
/** After a pause or a failure: only what is not there yet. */
export function resumeCopy(id: number, row?: Row): void {
  const copy = getCopy(id);
  if (!copy || copy.state === 'runs' || copy.state === 'done') return;
  const part = take(copy, row);
  // Why the last try failed is no longer true from here on, also before the PC has answered.
  copy.files.forEach((file) => { delete file.code; });
  setCopy(id, { state: 'reads', note: '', row: undefined, order: [], part, files: [...copy.files] });
  const entries = unprepared.get(id);
  const over = begin(id);
  void (entries ? prepare(id, entries, over) : handOver(id, over).catch((error) => fail(id, over, error)));
}

/** When the row of the source has ended, so has the copy. One that is not in its list any more was cleared away on another device: it was over by then. */
function watchCopy(id: number): void {
  const { from, row: number } = getCopy(id)!;
  let seen = false;
  const end = followRows(from, (rows) => {
    const copy = getCopy(id);
    const row = rows.find((one_) => one_.id === number);
    if (row) seen = true;
    if ((copy?.state !== 'runs' && copy?.state !== 'paused') || copy.row !== number) { end(); return; }
    if (row?.state === 'running' || !(row || seen)) return;
    end();
    // Paused: what arrived before the source stopped is not asked about again, also when no page shows its list any more.
    const part = take(copy, row);
    // With all of it there nothing is left to go on with or to try again, whatever the source calls it.
    const all = row?.state === 'done' || copy.files.every(({ there }) => there);
    if (copy.state === 'paused' && !all) { setCopy(id, { part, files: [...copy.files] }); return; }
    if (!row && !all) { setCopy(id, { state: 'failed', note: 'unknown', part: 0 }); return; }
    row?.left?.forEach(([n, code]) => { const file = copy.files[copy.order[n]]; if (file && !file.there) file.code = code; });
    setCopy(id, { state: all ? 'done' : row?.state === 'cancelled' ? 'stopped' : 'failed', note: all ? '' : row?.code ?? '', part: 0, files: [...copy.files] });
    copied.forEach((tell) => tell(copy));
  });
}

const copied = new Set<(copy: Copy) => void>();
/** Called when a copy has ended, to read the folder again into which it went. */
export const onCopied = (listener: (copy: Copy) => void): (() => void) => { copied.add(listener); return () => { copied.delete(listener); }; };
