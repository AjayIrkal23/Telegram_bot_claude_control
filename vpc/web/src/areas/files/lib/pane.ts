import { createContext, useContext } from 'react';
import { go } from '../../../core/index.ts';
import type { Ref } from '../types/files.ts';
import { pathTo } from './refs.ts';

/** The preference: on a computer the folders of both PCs stand side by side. */
export const BOTH = 'files.both';
/** From three PCs: the one that the second half shows, the one that he used last. */
export const OTHER = 'files.other';

/**
 * Where a folder stands. Alone on the page, going into another one is a page of its own, with a way back. `beside` the folder of the PC on view only its own
 * half changes, and `peer` says what the other half shows: that is where "Copy to girni" goes. An empty `peer.dir.path` means that no folder is on view
 * there, so he is asked for one. `both`: the preference, where there is room for it.
 */
export type Pane = {
  enter: (pc: string, to: Ref, root: boolean) => void; show?: (pc: string, here: Ref) => void;
  peer?: { pc: string; dir: Ref }; beside?: boolean; both?: boolean;
};
export const PaneContext = createContext<Pane>({ enter: (pc, to, root) => go(pathTo(pc, to, root)) });
export const usePane = (): Pane => useContext(PaneContext);
