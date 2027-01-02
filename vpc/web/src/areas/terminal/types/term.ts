/** A row of the topic `terms` (contracts 10.4). */
export type TermRow = {
  id: string; title: string; root: boolean; folder: string; command: string; created: number; dead: boolean; status: number | null; viewers: number;
};
/** A row of the topic `claude`: a session of Claude is a terminal too, with the id `c<key>`. */
export type ClaudeRow = { key: string; label: string; folder: string; dead: boolean };

/** What the PC says of the program in front (contracts 13). */
export type TermState = { alternate_on: boolean; mouse: boolean; command: string; folder: string; dead: boolean; status: number | null };

/**
 * - `connecting`: on the way, for the first time or again. What was seen stays on view.
 * - `open`: keys arrive.
 * - `away`: the PC does not answer now; it goes on by itself.
 * - `locked`: the unlock is over.
 * - `ended`: what ran in it has ended, its last words can be read. `gone`: there is no such terminal any more.
 */
export type Phase = 'connecting' | 'open' | 'away' | 'locked' | 'ended' | 'gone';
/** `why`: the PC answers, but does not open it, and these are its words. */
export type LineState = { phase: Phase; title: string; state: TermState | null; status: number | null; why?: string };

/** Which terminal, on which PC. */
export type Place = { pc: string; id: string };

/** What `term.folders` answers. */
export type Folders = { home: string; recent: string[]; projects: { name: string; path: string }[] };

export type Found = { line: number; from: number; to: number };
export type PathLink = { from: number; to: number; path: string; line?: number; column?: number };
export type Command = { name: string; text: string };

/** What the rest of the area sees of xterm.js. Tests put another one in its place. */
export interface Emulator {
  write(data: Uint8Array, drawn: () => void): void;
  /** Takes everything away before the PC draws the screen anew. */
  reset(): void;
  /** As many columns and rows as fit now; null while it is not on view. */
  fit(): { cols: number; rows: number } | null;
  size(): { cols: number; rows: number };
  font(px: number): void;
  focus(): void;
  blur(): void;
  /** Marked as a paste for programs that know that. */
  paste(text: string): void;
  selection(): string;
  /** The text that is on view now. */
  screen(): string;
  /** Whether the program asked for the mouse, and whether it wants arrow keys in their second form. */
  readonly mouse: boolean;
  readonly arrows: boolean;
  dispose(): void;
}

export type EmulatorEvents = {
  data(bytes: Uint8Array): void;
  /** A key that the app keeps for itself; true: it was one. */
  own(event: KeyboardEvent): boolean;
  /** From the keyboard of a computer. Nothing of it has gone yet. */
  pasted(text: string): void;
  /** He turned the wheel or swiped upwards where no program wants to know: the history. */
  back(): void;
  link(address: string): void;
  path(link: PathLink): void;
  /** A program has put something into the clipboard. */
  copied(text: string): void;
  size(cols: number, rows: number): void;
  /** Two fingers: how much larger. */
  pinch(factor: number, done: boolean): void;
  /** He tapped, or held his finger on it. */
  tap(): void;
  hold(): void;
};
export type EmulatorNeed = {
  host: HTMLElement; font: number; touch: boolean; windows: boolean;
  /** Whether a program has the whole screen. tmux itself always takes it, so xterm cannot tell. */
  full(): boolean;
  on: EmulatorEvents;
};
