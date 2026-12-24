export type System = 'linux' | 'windows';

/** What a page says and does differently because of the system of the PC (contracts 24). */
export type SystemWords = {
  system: System;
  /** The tab, its page, every button to it. */
  terminal: string;
  asRoot: string;
  /** The mark on a terminal, a tab, a file. */
  root: string;
  superKey: string;
  /** What to type at the PC for a pairing code. */
  pair: string;
  path: Paths;
};

export type Paths = {
  isAbsolute(text: string): boolean;
  /** Every folder on the way, the disk first. */
  parts(path: string): { name: string; path: string }[];
  join(folder: string, name: string): string;
  name(path: string): string;
  folder(path: string): string;
  /** The PC checks again, and its answer counts. */
  validName(name: string): boolean;
};
