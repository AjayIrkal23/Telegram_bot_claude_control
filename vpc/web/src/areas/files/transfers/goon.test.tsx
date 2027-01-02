import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { VpcError } from '../../../core/net/error.ts';
import { Topics } from '../../../core/net/topics.ts';
import { go } from '../../../core/state/nav.ts';
import { goOnAll, retryAll } from './queue/all.ts';
import type { Row } from './types.ts';
import { emptyQueue, mark, openApp, row, sheet, type Pcs } from './testing/page.tsx';

beforeEach(() => { vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 390); });
afterEach(async () => { await emptyQueue(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const press = async (name: string, inside: { getByRole: typeof screen.getByRole } = screen) => settle(async () => { fireEvent.click(inside.getByRole('button', { name })); });
const card = async () => within(await screen.findByRole('region', { name: 'mercy to girni' }));
const wait = (ms = 200) => settle(async () => { await new Promise((done) => { setTimeout(done, ms); }); });
const ok = (query: URLSearchParams) => Response.json({ id: query.get('copy') });
/** An answer that comes when the test says so. */
function later() {
  let now!: () => void;
  const held = new Promise<void>((done) => { now = done; });
  return { held, now: () => settle(async () => now()) };
}

/** Both PCs with a source that notes what it is told. */
async function both(answer: (query: URLSearchParams, n: number) => Response | Promise<Response> = ok, ready: (pcs: Pcs) => void = () => {}, before: (pcs: Pcs) => void = () => {}) {
  const pcs = await openApp(['mercy', 'files'], { before });
  const told: URL[] = [];
  pcs.mercy.more['files.download'] = () => ({ url: `/dl/D${told.length}`, name: 'x', id: 'd' });
  vi.stubGlobal('fetch', vi.fn(async (address: string) => { const url = new URL(address); told.push(url); return answer(url.searchParams, told.length); }));
  ready(pcs);
  const says = async (more: Partial<Row>) => settle(async () => pcs.links.mercy.tell('transfers', {
    rows: [row({ id: told[0].searchParams.get('copy')!, dir: 'down', peer: 'girni', state: 'running', folder: '/home/mercy', ended: undefined, files: 3, size: 3000, done: 1000, ...more })],
  }));
  return { pcs, told, says };
}
/** Selects them on mercy, says Downloads on girni, and goes to the page of the transfers. `then`: what happens at that very tap. */
async function copyOver(files: string[], then: () => void = () => {}, page = ['mercy', 'files', 'transfers']): Promise<void> {
  await mark(...files);
  await press('Copy to girni');
  await waitFor(() => expect(sheet().getByText('Copy to Downloads').closest('button')).toHaveProperty('disabled', false));
  await settle(async () => { fireEvent.click(sheet().getByText('Copy to Downloads')); then(); });
  await settle(async () => go(page));
}

it.each([
  ['"Go on with the copy" of its card', 'paused', async () => press('Go on with the copy', await card())],
  ['"Go on" for all', 'paused', async () => settle(async () => goOnAll())],
  ['"Try all again"', 'refused', async () => settle(async () => retryAll())],
])('does not ask about what had arrived meanwhile, after %s', async (_name, how, again) => {
  const refused = () => Response.json({ code: 'refused', msg: 'No.' }, { status: 409 });
  const { pcs, told, says } = await both((query, n) => (how === 'refused' && n === 1 ? refused() : ok(query)));
  await copyOver(['report.pdf', 'notes.txt', 'film.mp4']);
  await waitFor(() => expect(told).toHaveLength(1));
  const asked = pcs.girni.of('files.upload').map(({ dir, name }) => `${dir}/${name}`);
  if (how === 'paused') { await says({ over: '2', files_done: 1 }); await press('Pause the copy', await card()); }
  // Two more were through before the source had stopped: they lie on girni, and the row of the source says so.
  for (const path of [asked[1], asked[2]]) pcs.girni.files.set(path, new Uint8Array());
  await says({ over: '6', files_done: 2, state: 'cancelled' });
  await again();
  await wait();
  // The text and not the element: a failed expectation that holds an element makes vitest write out the whole page.
  expect(screen.queryByText(/on girni already/)?.textContent).toBeUndefined();
  expect(told[1]?.searchParams.get('of')).toBe('1');
}, 30_000);

it.each([
  ['the line to the target is broken', 'offline'],
  ['the target waits for its PIN', 'locked'],
  ['the answer of the target is on its way', 'files.upload'],
  ['the answer of the source is on its way', 'files.download'],
])('hands a copy over once when he stops and tries it again while %s', async (_name, what) => {
  const answer = later();
  let [shut, count] = [what === 'offline' || what === 'locked', 0];
  const { pcs, told } = await both(ok, (all) => {
    if (shut) all.girni.refuse = (id) => (shut && id === 'files.upload' ? new VpcError(what, '') : null);
    if (what === 'files.upload') all.girni.more['files.upload'] = async () => { const n = count += 1; await answer.held; return { url: `/up/user${n}`, offset: 0, id: `r${n}` }; };
    if (what === 'files.download') all.mercy.more['files.download'] = async () => { const n = count += 1; if (n === 1) await answer.held; return { url: `/dl/D${n}`, name: 'x', id: 'd' }; };
  });
  // A PC that answers "locked" says so on its link too; else the page would ask again at once, for ever.
  await copyOver(['report.pdf'], () => { if (what === 'locked') pcs.links.girni.set({ unlocked: false }); });
  if (what === 'files.download') await waitFor(() => expect(count).toBe(1));
  await press('Stop the copy', await card());
  await press('Try the copy again', await card());
  shut = false;
  await answer.now();
  await settle(async () => { pcs.links.girni.set({ unlocked: true }); window.dispatchEvent(new Event('online')); });
  await wait(300);
  expect(told).toHaveLength(1);
}, 30_000);

const NORMAL = { 'files.upload': { url: '/up/user2', offset: 0, id: 'r2' }, 'files.room': { free: 1e12, total: 2e12 } };
it.each([
  ['refuses the question about room', 'files.room', () => { throw new VpcError('refused', 'The old question was refused.'); }, 'The old question was refused.'],
  ['says that the name is taken', 'files.upload', () => { throw new VpcError('refused', '', { reason: 'exists' }); }, 'There is something with that name.'],
  ['says that there is no room', 'files.room', () => ({ free: 0, total: 2e12 }), /Not enough room/],
] as const)('writes nothing from a run that he had stopped, also when the target %s late', async (_name, asked, late, trace) => {
  const answer = later();
  let count = 0;
  const { told, says } = await both(ok, (pcs) => {
    pcs.girni.more[asked] = async () => {
      if ((count += 1) > 1) return NORMAL[asked];
      await answer.held;
      return late();
    };
  });
  await copyOver(['report.pdf']);
  await press('Stop the copy', await card());
  await press('Try the copy again', await card());
  await waitFor(() => expect(told).toHaveLength(1));
  await answer.now();
  await wait();
  await says({ files: 1 });                                   // draws the card again, with what the copy holds now
  expect(screen.queryByText(trace)?.textContent).toBeUndefined();
  expect((await card()).getByText('mercy sends it by itself. You can close the app.')).toBeTruthy();
}, 30_000);

it('keeps the question of the newer run when the stopped one is given its address late', async () => {
  const answer = later();
  let count = 0;
  const { pcs } = await both(ok, (all) => {
    all.girni.more['files.upload'] = async () => {
      if ((count += 1) > 1) throw new VpcError('refused', '', { reason: 'exists' });
      await answer.held;
      return { url: '/up/user1', offset: 0, id: 'r1' };
    };
  });
  await copyOver(['report.pdf']);
  await press('Stop the copy', await card());
  await press('Try the copy again', await card());
  const asks = 'is on girni already.';
  expect((await screen.findByText(asks)).textContent).toBe(`report.pdf ${asks}`);
  await answer.now();
  await wait();
  await settle(async () => pcs.links.mercy.tell('transfers', { rows: [row({ id: 'other' })] }));          // draws the card again
  expect(screen.queryByText(asks)?.textContent).toBe(`report.pdf ${asks}`);
}, 30_000);

it('does not say that the newer run waits for the line because the stopped one did', async () => {
  const answer = later();
  let count = 0;
  await both(ok, (all) => {
    all.girni.more['files.upload'] = async () => {
      if ((count += 1) > 1) return new Promise(() => {});
      await answer.held;
      throw new VpcError('offline', '');
    };
  });
  await copyOver(['report.pdf']);
  await press('Stop the copy', await card());
  await press('Try the copy again', await card());
  await answer.now();
  await wait();
  expect(screen.queryByText('Waits for the line')?.textContent).toBeUndefined();
}, 30_000);

it('stays stopped when the source answers afterwards, and tells the source to end it once more', async () => {
  const answer = later();
  const { pcs, told } = await both(async (query) => { await answer.held; return ok(query); });
  await copyOver(['report.pdf']);
  await waitFor(() => expect(told).toHaveLength(1));
  await press('Stop the copy', await card());
  await answer.now();
  await wait();
  expect((await card()).getByText('Stopped')).toBeTruthy();
  // The first stop may have reached the source before it knew this copy.
  const id = told[0].searchParams.get('copy');
  expect(pcs.mercy.of('transfers.cancel')).toEqual([{ id }, { id }]);
}, 30_000);

it('ends at the source a copy that his "Stop" overtook, also when the answer of the source is lost', async () => {
  const answer = later();
  const runs = new Set<string>();                  // as vpc/agent/transfer.py: a cancel of a row that it does not know is refused
  const { told } = await both(async (query) => { await answer.held; runs.add(query.get('copy')!); throw new TypeError('Failed to fetch'); }, (pcs) => {
    pcs.mercy.more['transfers.cancel'] = ({ id }: { id: string }) => { if (!runs.delete(id)) throw new VpcError('not_found', 'That is over already.'); return null; };
  });
  await copyOver(['report.pdf']);
  await waitFor(() => expect(told).toHaveLength(1));
  await press('Stop the copy', await card());
  await answer.now();
  await settle(async () => { window.dispatchEvent(new Event('online')); });          // ends the pause before the next try
  await waitFor(() => expect([...runs]).toEqual([]), { timeout: 3000 });
}, 30_000);

it('does not ask about what had arrived before the source stopped, when no page shows its list any more', async () => {
  // The topics of mercy as the app holds them: a list that nobody looks at keeps what it had.
  const [topics, subs] = [new Topics(), new Map<number, object>()];
  let [ids, rows]: [number, Row[]] = [0, []];
  const data = (args: object) => ({ rows: 'live' in args ? rows.filter((one) => one.state === 'running') : rows });
  topics.connected({ sub: async (_topic, args, id) => { subs.set(id, args); queueMicrotask(() => topics.event(id, data(args))); }, unsub: (id) => { subs.delete(id); }, nextId: () => (ids += 1) });
  const { pcs, told } = await both(ok, undefined, ({ links }) => {
    const own = links.mercy.topic.bind(links.mercy);
    links.mercy.topic = (topic: string, args: object = {}) => (topic === 'transfers' ? topics.use(topic, args) : own(topic, args));
  });
  const says = async (more: Partial<Row>) => settle(async () => {
    rows = [row({ id: told[0].searchParams.get('copy')!, dir: 'down', peer: 'girni', state: 'running', folder: '/home/mercy', ended: undefined, files: 3, size: 3000, done: 1000, ...more })];
    subs.forEach((args, id) => topics.event(id, data(args)));
  });
  await copyOver(['report.pdf', 'notes.txt', 'film.mp4'], undefined, ['mercy', 'files']);
  await waitFor(() => expect(told).toHaveLength(1));
  const asked = pcs.girni.of('files.upload').map(({ dir, name }) => `${dir}/${name}`);
  await says({ over: '0', files_done: 0 });
  const strip = () => within(screen.getByRole('region', { name: 'Transfers' }));
  await press('Pause', strip());
  // The source has not heard of the pause yet: one more note of its progress, with one file through.
  pcs.girni.files.set(asked[0], new Uint8Array());
  await says({ over: '1', files_done: 1 });
  await wait(800);                                                  // longer than a topic lingers after the last who looked at it
  pcs.girni.files.set(asked[1], new Uint8Array());
  await says({ over: '3', files_done: 2, state: 'cancelled' });
  await press('Go on', strip());
  await wait(400);
  expect(told[1]?.searchParams.get('of')).toBe('1');
}, 30_000);

it('notes of a paused copy only what had not arrived, and that the source had taken it over', async () => {
  localStorage.clear();
  const { told, says } = await both();
  await copyOver(['report.pdf', 'notes.txt', 'film.mp4']);
  await waitFor(() => expect(told).toHaveLength(1));
  await says({ over: '1', files_done: 1 });
  await press('Pause the copy', await card());
  await says({ over: '3', files_done: 2, state: 'cancelled' });
  const notes = () => Object.keys(localStorage).filter((key) => key.startsWith('vpc-unsent:')).flatMap((key) => Object.values(JSON.parse(localStorage.getItem(key)!)).flat());
  await waitFor(() => expect(notes()).toMatchObject([{ from: 'mercy', pc: 'girni', n: 1, name: 'film.mp4', begun: true }]), { timeout: 3000 });
}, 30_000);
