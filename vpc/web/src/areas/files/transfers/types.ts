import type { Ref } from '../types/files.ts';

/** What he chose, shared or let go over the page: files with the folders in which they lay, and folders, also empty ones. */
export type Picked = {
  files: { file: File; folders: string[] }[];
  folders: string[][];
  /** What cannot be sent, with the reason in a few words. */
  left: { name: string; why: string }[];
};

/**
 * - `waits`: its turn has not come; `runs`; `checks`: all of it is there, and both sides compare.
 * - `again`: the line is broken; `locked`: the PC wants its PIN first. Both go on by themselves as soon as they can.
 * - `paused`: his word; `taken`: there is something with that name, and he has to say what to do.
 */
export type State = 'waits' | 'runs' | 'checks' | 'again' | 'locked' | 'paused' | 'taken' | 'done' | 'failed' | 'stopped';
export type Policy = 'both' | 'replace' | 'skip';

/** One file on its way into a PC. */
export type Item = {
  id: number; batch: number; pc: string; root: boolean;
  file: File; size: number; mtime: number;
  dir: Ref; name: string;
  /** Its name on this device, when the PC gets it under another one. */
  was?: string;
  replace: boolean; state: State; sent: number; error: string;
  /** The row of the topic `transfers`, and the address where it goes on; `start`: from which byte, as long as nothing was sent there. */
  row?: string; address?: string; start?: number;
  /** Only `false` says something: vpc-root saved it, and nobody could compare. */
  checked?: boolean;
  /** Its place in the database of what other apps have shared. */
  shared?: string;
};

/** What he sent in one go. Nothing of it moves before `open`: first there has to be room, and the folders. */
export type Batch = {
  id: number; pc: string; dir: Ref; root: boolean;
  state: 'asks' | 'full' | 'open' | 'failed'; note: string;
  left: Picked['left']; policy?: Policy;
};

/** Files from one PC to another. The PCs do it themselves; the page only prepares it and hands it over. `kept`: he said "Skip", so it is there and was not copied. */
export type Source = { ref: Ref; name: string; size: number; mtime: number; dir: Ref; as: string; replace: boolean; there?: boolean; kept?: boolean; code?: string };
export type Copy = {
  id: number; from: string; to: string; dir: Ref;
  /** The folder in which he has selected them. */
  source: Ref;
  state: 'reads' | 'full' | 'taken' | 'runs' | 'paused' | 'done' | 'failed' | 'stopped'; note: string;
  /** While `from` has not heard of a stop or a pause: what the card says instead. */
  unheard?: string;
  files: Source[]; left: Picked['left']; policy?: Policy;
  /** Numbers of `files` in the order in which they were handed over, and the row in the books of both PCs. After a pause it gets a new one: `rows` has all of them. */
  order: number[]; row?: string; rows: string[];
  /** Since a pause: the bytes that `to` has of files that are not all there, and the file that was on its way. */
  part?: number; now?: string;
};

/** A row of the topic `transfers` (contracts 10.4, 22.1, 22.6). */
export type Row = {
  id: string; dir: 'up' | 'down'; name: string; folder: string; folder_b?: string; size?: number; done: number;
  state: 'running' | 'waiting' | 'done' | 'failed' | 'cancelled'; via: 'app' | 'chat'; device?: string; started: number; ended?: number; code?: string;
  checked?: boolean; root?: boolean; peer?: string; files?: number; files_done?: number; over?: string; left?: [number, string][]; now?: string;
};
