import type { Desk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';
import type { Entry, Git, Place, Project } from './code.ts';

export type Room = 'phone' | 'middle' | 'wide';
/** Where the cursor is, and so the keyboard of a phone: in the text, or in the find bar. */
export type Typing = 'text' | 'field' | null;
/** What the part beside the text shows. */
export type SideView = 'files' | 'search' | 'changes';

/** What lies over the page. One at a time. */
export type Over =
  | { kind: 'side' } | { kind: 'projects' } | { kind: 'names' } | { kind: 'line' } | { kind: 'more' } | { kind: 'help' }
  | { kind: 'close'; file: OpenFile }
  | { kind: 'entry'; entry: Item }
  | { kind: 'name'; for: 'file' | 'folder' | 'rename'; at: string; item?: Item };

/** An entry of the tree with its whole path. */
export type Item = Entry & { path: string };
export type Ask = (over: Over | null) => void;

/** What the parts of the page share. */
export type Work = {
  desk: Desk; git: Git | null; project: Project | null; room: Room; touch: boolean;
  ask: Ask;
  open: (path: string, place?: Place) => void;
  /** A terminal in this folder, in the place of the project's. */
  terminalIn: ((folder: string) => void) | null;
  view: SideView; setView: (view: SideView) => void;
  diff: Compared | null; setDiff: (diff: Compared | null) => void;
};
export type Compared = { path: string; base: 'head' | 'index' };
