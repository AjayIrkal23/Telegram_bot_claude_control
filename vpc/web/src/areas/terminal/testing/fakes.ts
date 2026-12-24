import { vi } from 'vitest';
import type { Emulator, EmulatorNeed, TermRow } from '../types/term.ts';

/** In place of xterm.js, which needs a window that draws: it keeps what it was given, and a test plays the keys and fingers. */
export class FakeEmulator implements Emulator {
  static all: FakeEmulator[] = [];
  readonly need: EmulatorNeed;
  text = '';
  mouse = false;
  arrows = false;
  px: number;
  focused = 0;
  gone = false;
  selected = '';
  constructor(need: EmulatorNeed) { this.need = need; this.px = need.font; FakeEmulator.all.push(this); }
  write(data: Uint8Array, drawn: () => void) { this.text += new TextDecoder().decode(data); drawn(); }
  reset() { this.text = ''; }
  fit() { return this.size(); }
  size() { return { cols: 80, rows: 24 }; }
  font(px: number) { this.px = px; }
  focus() { this.focused += 1; }
  blur() {}
  paste(text: string) { this.need.on.data(new TextEncoder().encode(`\x1b[200~${text.replace(/\n/g, '\r')}\x1b[201~`)); }
  selection() { return this.selected; }
  screen() { return this.text; }
  dispose() { this.gone = true; }
  /** A key of a computer, as xterm asks about it: true when the app keeps it. */
  key(init: KeyboardEventInit): boolean { return this.need.on.own(new KeyboardEvent('keydown', init)); }
}

/** The PC's side of /ws/term. */
export class FakeWire extends EventTarget {
  static all: FakeWire[] = [];
  readyState: number = WebSocket.OPEN;
  binaryType = '';
  readonly url: string;
  sent: any[] = [];
  onmessage: ((event: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  constructor(url: string) { super(); this.url = url; FakeWire.all.push(this); queueMicrotask(() => this.dispatchEvent(new Event('open'))); }
  send(data: unknown) { this.sent.push(typeof data === 'string' ? JSON.parse(data) : new TextDecoder().decode(data as Uint8Array)); }
  close() { this.readyState = WebSocket.CLOSED; this.dispatchEvent(new Event('close')); }
  say(message: object) { this.onmessage?.({ data: JSON.stringify(message) }); }
  print(text: string) { this.onmessage?.({ data: new TextEncoder().encode(text).buffer }); }
  breaks() { this.close(); this.onclose?.(); }
  get ticket(): string { return this.sent[0]?.ticket; }
  get keys(): string { return this.sent.filter((one) => typeof one === 'string').join(''); }
}

/** For `beforeEach`. The emulator itself is put in place by `vi.mock` in the test file. */
export function useFakes(): void {
  FakeEmulator.all = [];
  FakeWire.all = [];
  vi.stubGlobal('WebSocket', Object.assign(FakeWire, { OPEN: 1, CLOSED: 3, CONNECTING: 0, CLOSING: 2 }));
}

const now = () => Math.round(Date.now() / 1000);
export const row = (id: string, more: Partial<TermRow> = {}): TermRow => ({
  id, title: id, root: false, folder: '/home/mercy/CODE_FILES/face_detect', command: 'zsh', created: now() - 720, dead: false, status: null, viewers: 0, ...more,
});
export const FOLDERS = {
  home: '/home/mercy', recent: ['/home/mercy/CODE_FILES/face_detect', '/etc'],
  projects: [{ name: 'face_detect', path: '/home/mercy/CODE_FILES/face_detect' }, { name: 'rokotoko', path: '/home/mercy/CODE_FILES/rokotoko' }],
};

/** Answers of the PC that every test needs. */
export const answers = (more: Record<string, unknown> = {}) => {
  let ticket = 0;
  return (id: string, args: any) => {
    const given = more[id];
    if (given !== undefined) return typeof given === 'function' ? given(args) : given;
    if (id === 'term.attach' || id === 'term.root.attach') { ticket += 1; return { ticket: `T${ticket}` }; }
    if (id === 'term.folders') return FOLDERS;
    if (id === 'term.new' || id === 'term.root.new') return { id: 'tffffffff' };
    return undefined;
  };
};
