import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { VpcError } from '../../../core/index.ts';
import { Line } from './line.ts';

/** The PC's side of /ws/term. */
class Wire {
  readyState: number = WebSocket.OPEN;
  binaryType = '';
  sent: any[] = [];
  onmessage: ((event: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  ticket: string;
  constructor(ticket: string) { this.ticket = ticket; }
  send(data: unknown) { this.sent.push(typeof data === 'string' ? JSON.parse(data) : new TextDecoder().decode(data as Uint8Array)); }
  close() { this.readyState = WebSocket.CLOSED; }
  say(message: object) { this.onmessage?.({ data: JSON.stringify(message) }); }
  print(size: number) { this.onmessage?.({ data: new Uint8Array(size).buffer }); }
  breaks() { this.readyState = WebSocket.CLOSED; this.onclose?.(); }
  get keys() { return this.sent.filter((one) => typeof one === 'string'); }
  get acks() { return this.sent.filter((one) => one.t === 'ack').map(({ n }) => n); }
  get seen() { return this.sent.filter((one) => one.t === 'seen').map(({ on }) => on); }
}

let wires: Wire[];
let tickets: (() => Promise<string>)[];
let resets: number;
let unseen: number;
let draw: (drawn: () => void) => void;
const made = () => new Line({
  ticket: (cols, rows) => (tickets.shift() ?? (async () => `T${wires.length}-${cols}x${rows}`))(),
  open: (ticket) => { const wire = new Wire(ticket); wires.push(wire); return wire as unknown as WebSocket; },
  size: () => ({ cols: 80, rows: 24 }), write: (_, drawn) => draw(drawn), reset: () => { resets += 1; }, unseen: () => { unseen += 1; },
});
const type = (line: Line, text: string) => line.send(new TextEncoder().encode(text));
const open = async (line: Line) => {
  line.allow(true, false);
  await vi.advanceTimersByTimeAsync(0);
  wires.at(-1)!.say({ t: 'ok', id: 't1', title: 'build', root: false });
  return wires.at(-1)!;
};

beforeEach(() => { vi.useFakeTimers(); [wires, tickets, resets, unseen, draw] = [[], [], 0, 0, (drawn) => drawn()]; });
afterEach(() => { vi.useRealTimers(); });

it('opens with a ticket, says its size and passes keys on', async () => {
  const line = made();
  const wire = await open(line);
  expect(wire.ticket).toBe('T0-80x24');
  expect(line.get()).toMatchObject({ phase: 'open', title: 'build' });
  expect(type(line, 'ls\r')).toBe(true);
  expect(wire.sent).toEqual([{ t: 'resize', cols: 80, rows: 24 }, { t: 'seen', on: true }, 'ls\r']);
  type(line, 'x'.repeat(100_000));
  expect(wire.keys.slice(1).every((part) => part.length <= 32 * 1024)).toBe(true);
  expect(wire.keys.slice(1).join('')).toHaveLength(100_000);
});

it('says how much is drawn, not how much has come', async () => {
  const waiting: (() => void)[] = [];
  draw = (drawn) => waiting.push(drawn);
  const wire = await open(made());
  for (let i = 0; i < 5; i += 1) wire.print(10_000);
  expect(wire.acks).toEqual([]);
  waiting.forEach((drawn) => drawn());
  expect(wire.acks).toEqual([20_000, 40_000]);
});

it('comes back by itself with a new ticket, and types nothing that was typed into the dead line', async () => {
  const line = made();
  const first = await open(line);
  first.breaks();
  expect(line.get().phase).toBe('away');
  expect(type(line, 'rm -rf build\r')).toBe(false);
  await vi.advanceTimersByTimeAsync(400);
  expect(wires).toHaveLength(2);
  expect(wires[1].ticket).not.toBe(first.ticket);
  wires[1].say({ t: 'ok', id: 't1', title: 'build', root: false });
  expect([line.get().phase, resets]).toEqual(['open', 2]);
  expect(wires[1].keys).toEqual([]);
  wires[1].print(20_000);
  expect(wires[1].acks).toEqual([20_000]);                                 // counted anew for this connection
  first.print(50_000);
  first.say({ t: 'exit', status: 0 });
  expect(line.get().phase).toBe('open');                                   // what an old one still says does not count
});

it('waits longer each time, and not at all when the PC is back or he asks', async () => {
  const line = made();
  await open(line);
  wires[0].breaks();
  const refuse = async () => { throw new VpcError('timeout', 'x'); };
  tickets = [refuse, refuse, refuse];
  await vi.advanceTimersByTimeAsync(400 + 800 + 1599);
  expect(wires).toHaveLength(1);
  tickets = [];
  line.again();
  await vi.advanceTimersByTimeAsync(0);
  expect(wires).toHaveLength(2);
  line.allow(false, false);
  expect(line.get().phase).toBe('away');
  await vi.advanceTimersByTimeAsync(60_000);
  expect(wires).toHaveLength(2);                                           // the PC is away: no knocking
  line.allow(true, false);
  await vi.advanceTimersByTimeAsync(0);
  expect(wires).toHaveLength(3);
});

it('ends when the unlock ends, and comes back with the next one', async () => {
  const line = made();
  const wire = await open(line);
  line.allow(false, true);
  expect([line.get().phase, wire.readyState]).toEqual(['locked', WebSocket.CLOSED]);
  line.allow(true, false);
  await vi.advanceTimersByTimeAsync(0);
  expect(wires).toHaveLength(2);
  tickets = [async () => { throw new VpcError('locked', 'x'); }];
  wires[1].breaks();
  await vi.advanceTimersByTimeAsync(400);
  expect(line.get().phase).toBe('locked');
});

it('keeps the reason that the PC gives, until it is open or the PC is away', async () => {
  const line = made();
  tickets = [async () => { throw new VpcError('refused', 'tmux is not installed.'); }];
  line.allow(true, false);
  await vi.advanceTimersByTimeAsync(0);
  expect(line.get()).toMatchObject({ phase: 'away', why: 'tmux is not installed.' });
  await vi.advanceTimersByTimeAsync(400);
  wires[0].say({ t: 'error', code: 'busy', msg: 'Too many pages show it.' });
  wires[0].breaks();
  expect(line.get().why).toBe('Too many pages show it.');
  await vi.advanceTimersByTimeAsync(800);
  wires[1].say({ t: 'ok', id: 't1', title: 'build', root: false });
  expect(line.get()).toMatchObject({ phase: 'open', why: undefined });
  tickets = [async () => { throw new VpcError('offline', 'x'); }];
  wires[1].breaks();
  await vi.advanceTimersByTimeAsync(400);
  expect(line.get()).toMatchObject({ phase: 'away', why: undefined });      // the page says that by itself
});

it('knows how it ended', async () => {
  const failed = made();
  (await open(failed)).say({ t: 'exit', status: 3 });
  expect(failed.get()).toMatchObject({ phase: 'ended', status: 3 });
  wires.at(-1)!.breaks();
  await vi.advanceTimersByTimeAsync(20_000);
  expect(failed.get().phase).toBe('ended');                                // its last words stay on view
  const well = made();
  const wire = await open(well);
  wire.say({ t: 'exit', status: 0 });
  wire.say({ t: 'exit', status: null });
  expect(well.get()).toMatchObject({ phase: 'gone', status: 0 });
  const killed = made();
  const last = await open(killed);
  last.say({ t: 'state', alternate_on: false, mouse: false, command: '', folder: '/', dead: true, status: null });
  last.say({ t: 'exit', status: null });
  expect(killed.get()).toMatchObject({ phase: 'ended', status: null });     // a signal ended it: no number, and it is still there
  tickets = [async () => { throw new VpcError('not_found', 'x'); }];
  const closed = made();
  closed.allow(true, false);
  await vi.advanceTimersByTimeAsync(0);
  expect(closed.get().phase).toBe('gone');
});

it('acknowledges nothing while it is hidden, and says that something was printed', async () => {
  const line = made();
  const wire = await open(line);
  line.hide(true);
  for (let i = 0; i < 4; i += 1) wire.print(30_000);
  expect([wire.acks, unseen]).toEqual([[], 4]);
  line.hide(false);
  expect(wire.acks).toEqual([120_000]);
  wire.print(100);
  expect(unseen).toBe(4);
});

it('tells the PC whether he can see it: not behind another tab, and not while the page is in the background', async () => {
  const away = vi.spyOn(document, 'hidden', 'get').mockReturnValue(false);
  const line = made();
  line.hide(true);
  const wire = await open(line);
  line.hide(false);
  away.mockReturnValue(true);
  line.seen();
  line.hide(true);
  away.mockReturnValue(false);
  line.seen();                                                             // the page is in front again, this terminal is not
  line.hide(false);
  expect(wire.seen).toEqual([false, true, false, false, false, true]);
  away.mockReturnValue(true);
  wire.breaks();
  await vi.advanceTimersByTimeAsync(400);
  wires[1].say({ t: 'ok', id: 't1', title: 'build', root: false });
  expect(wires[1].seen).toEqual([false]);                                  // a new connection hears it anew
  away.mockRestore();
});
