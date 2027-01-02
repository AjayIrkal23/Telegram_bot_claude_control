import { ticketSocket } from '../../core/index.ts';
import { createEmulator } from './emulator/emulator.ts';
import { clean, withHeld, type Held } from './input/typing.ts';
import { Line } from './line/line.ts';
import type { Emulator, EmulatorEvents, LineState } from './types/term.ts';

const FIT_MS = 150;                     // a window that is being dragged, a keyboard that comes up: one size at the end
/** What xterm.js says by itself: focus (tmux asks for it), answers to a program, the mouse. The PC has the same list (`agent/sockets.py`), but for the mouse. */
const BY_ITSELF = /^(?:\x1b(?:\[(?:[?>]?[\d;]*(?:[cnRtIO]|\$y)|\?\d+u|<[\d;]+[Mm])|[\]P][^\x07\x1b]+(?:\x07|\x1b\\)))+$/;
const encoder = new TextEncoder();
const decoder = new TextDecoder();

export type Latch = false | 'once' | 'locked';
export type StageState = { line: LineState; ctrl: Latch; alt: Latch };
export type StageNeed = {
  host: HTMLElement; pc: string; id: string; root: boolean; touch: boolean; windows: boolean; font: number;
  act: (id: string, args: object, opts: { quiet: true }) => Promise<any>;
  on: Omit<EmulatorEvents, 'data' | 'size'> & {
    /** He typed, and nobody took it. */
    lost(): void;
    unseen(): void;
  };
};

/** One terminal on the page: xterm.js, the connection behind it, the held keys of the row, and the size that fits. React only draws around it. */
export class Stage {
  readonly #need: StageNeed;
  readonly #line: Line;
  readonly #watch: ResizeObserver;
  #emulator: Emulator | null = null;
  #state: StageState;
  #listeners = new Set<() => void>();
  #timer = 0;
  #allowed: [boolean, boolean] = [false, false];
  #hidden = false;
  #wanted = false;
  #over = false;
  #taken = false;                       // whether the PC got what was sent last

  constructor(need: StageNeed) {
    this.#need = need;
    const act = need.root ? 'term.root.attach' : 'term.attach';
    this.#line = new Line({
      ticket: async (cols, rows) => (await need.act(act, { id: need.id, cols, rows }, { quiet: true })).ticket,
      open: (ticket) => ticketSocket(need.pc, '/ws/term', ticket),
      size: () => this.#emulator!.size(),
      write: (data, drawn) => this.#emulator?.write(data, drawn),
      reset: () => this.#emulator?.reset(),
      unseen: () => need.on.unseen(),
    });
    this.#state = { line: this.#line.get(), ctrl: false, alt: false };
    this.#line.subscribe(() => this.#set({ line: this.#line.get() }));
    this.#watch = new ResizeObserver(() => this.#later());
    void this.#start();
  }

  async #start(): Promise<void> {
    const { host, font, touch, windows, on } = this.#need;
    const emulator = await createEmulator({
      host, font, touch, windows, full: () => this.#state.line.state?.alternate_on ?? false,
      on: { ...on, data: (data) => this.#send(data), size: (cols, rows) => this.#line.resize({ cols, rows }) },
    });
    if (this.#over) { emulator.dispose(); return; }
    this.#emulator = emulator;
    emulator.fit();
    this.#watch.observe(host);
    this.#line.hide(this.#hidden);
    this.#line.allow(...this.#allowed);
    if (this.#wanted) this.focus();
    this.#set({});
  }

  get = (): StageState => this.#state;
  subscribe = (listener: () => void) => { this.#listeners.add(listener); return () => { this.#listeners.delete(listener); }; };
  #set(patch: Partial<StageState>): void {
    this.#state = { ...this.#state, ...patch };
    this.#listeners.forEach((listener) => listener());
  }

  // the connection

  allow(ready: boolean, locked: boolean): void {
    this.#allowed = [ready, locked];
    if (this.#emulator) this.#line.allow(ready, locked);
  }
  again(): void { this.#line.again(); }
  seen(): void { this.#line.seen(); }

  #send(data: Uint8Array): void {
    this.#taken = this.#line.send(data);
    if (!this.#taken && !BY_ITSELF.test(decoder.decode(data))) this.#need.on.lost();
  }

  // what goes in. The answer is whether it went: what did not go must not leave his field.

  /** Bytes as they are. */
  put(text: string): boolean {
    if (!text) return true;
    this.#send(encoder.encode(text));
    return this.#taken;
  }
  /** What he typed on a phone's keyboard, with the held keys of the row. */
  type(text: string): void { if (text) this.put(withHeld(text, this.takeHeld())); }
  #paste(text: string): boolean {
    this.#taken = false;
    this.#emulator?.paste(text);
    return this.#taken;
  }
  /** What he wrote, without Enter. It may have been copied from a page that hides keys in it (security.md 4, rule 8). Of several lines a shell would run each. */
  words(text: string): boolean {
    const safe = clean(text);
    return safe.includes('\n') ? this.#paste(safe) : this.put(safe);
  }
  /** A line of the field: as a paste, so that a program that knows pastes gets it in one piece, and then Enter. */
  line(text: string): boolean {
    const safe = clean(text);
    return (!safe || this.#paste(safe)) && this.put('\r');
  }
  get arrows(): boolean { return this.#emulator?.arrows ?? false; }

  /** One tap: for the next key. A second: until it is tapped again. */
  latch(which: 'ctrl' | 'alt'): void {
    const next: Record<string, Latch> = { false: 'once', once: 'locked', locked: false };
    this.#set({ [which]: next[String(this.#state[which])] });
  }
  /** The held keys, for the key that comes now. */
  takeHeld(): Held {
    const { ctrl, alt } = this.#state;
    if (ctrl === 'once' || alt === 'once') this.#set({ ctrl: ctrl === 'once' ? false : ctrl, alt: alt === 'once' ? false : alt });
    return { ctrl: Boolean(ctrl), alt: Boolean(alt) };
  }

  // what is seen

  #later(): void {
    clearTimeout(this.#timer);
    this.#timer = window.setTimeout(() => { if (!this.#hidden) this.#emulator?.fit(); }, FIT_MS);
  }
  hide(hidden: boolean): void {
    this.#hidden = hidden;
    this.#line.hide(hidden);
    if (!hidden) this.#emulator?.fit();
  }
  font(px: number): void {
    this.#emulator?.font(px);
    this.#emulator?.fit();
  }
  focus(): void {
    this.#wanted = !this.#emulator;          // it may still be on its way
    this.#emulator?.focus();
  }
  /** The unlock is over: what was printed is not seen or copied before the next one. tmux draws it anew then. */
  wipe(): void {
    this.#emulator?.reset();
    this.#line.forget();
  }
  selection(): string { return this.#emulator?.selection() ?? ''; }
  screen(): string { return this.#emulator?.screen() ?? ''; }

  stop(): void {
    this.#over = true;
    clearTimeout(this.#timer);
    this.#watch.disconnect();
    this.#line.stop();
    this.#emulator?.dispose();
    this.#emulator = null;
  }
}
