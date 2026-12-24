/** What the PC answers (contracts 10.3, 10.4 and 23). */
export type Project = { root: string; name: string; git: boolean };
export type Opened = {
  path: string; dir?: false; text: string; size: number; mtime: number; sha256: string; can_write: boolean; secret: boolean; project: Project | null;
};
export type OpenedFolder = { path: string; dir: true; project: Project };
export type Saved = { size?: number; mtime?: number; sha256: string; secret: boolean };
export type FileRow = { path: string; sha256: string; size: number; mtime: number; gone?: undefined } | { path: string; gone: true };

/** `index` and `work` are git's letters, `.` for nothing, `?` for a new file, `U` in both for a conflict. */
export type GitRow = { path: string; from?: string; index: string; work: string };
export type Repository = {
  root: string; branch: string; detached: boolean; upstream?: string; ahead: number; behind: number;
  state?: 'merging' | 'rebasing' | 'cherry-picking' | 'reverting' | 'bisecting'; rows: GitRow[]; ignored: string[]; more: boolean;
};
export type Git = Repository | { root: null; why: 'none' | 'no_git' | 'not_yours' | 'failed' };

/** A row of the search: `line` from 1, `col` from 0. `at` only where a long line was cut: where the place stands in `text`. */
export type Hit = { path: string; line: number; col: number; len: number; text: string; at?: number };
export type Query = { q: string; case: boolean; word: boolean; regex: boolean; only: string };

/** What of `files.list` the tree needs. */
export type Entry = { name: string; b?: string; type: 'dir' | 'file' | 'link' | 'other'; size: number };

/** A place in a file: `line` from 1, `col` from 0. */
export type Place = { line: number; col?: number; len?: number };

/** How the page speaks with the PC. A test puts another one in its place. */
export type Calls = {
  open(path: string, root: boolean): Promise<Opened | OpenedFolder>;
  save(path: string, text: string, sha256: string, root: boolean): Promise<Saved>;
};
