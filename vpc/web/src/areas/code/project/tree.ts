import type { Entry, Git, GitRow } from '../types/code.ts';
import type { Item } from '../types/page.ts';

/** What of the project is known: the entries of every folder that he has opened. `null`: on its way. */
export type Folders = ReadonlyMap<string, Entry[] | null>;
export type Row = { item: Item; deep: number; open?: boolean; waits?: boolean; mark: string; pale: boolean };

/** Looks up what git says of a path below the project, in one go for all rows. */
export type Marks = { letter: (path: string) => string; inside: (folder: string) => boolean; ignored: (path: string) => boolean; row: (path: string) => GitRow | undefined };

const NONE: Marks = { letter: () => '', inside: () => false, ignored: () => false, row: () => undefined };

/** The letter that counts: what lies in the folder now, else what is staged. A new file is `?` for git; here it says so. */
export const letterOf = ({ index, work }: GitRow): string => (work !== '.' ? work : index);

/** `relative` cuts the folder of the project off, with "/" between the names as git has it. */
export function marksOf(git: Git | null, relative: (path: string) => string): Marks {
  if (!git?.root) return NONE;
  const rows = new Map(git.rows.map((row) => [row.path.replace(/\/$/, ''), row]));
  const folders = new Set(git.rows.flatMap(({ path }) => path.split('/').slice(0, -1).map((_, i, parts) => parts.slice(0, i + 1).join('/'))));
  const ignored = new Set(git.ignored.map((path) => path.replace(/\/$/, '')));
  /** A new or ignored folder is named alone, and stands for everything in it. */
  const above = <T>(path: string, find: (part: string) => T | undefined): T | undefined => {
    const parts = path.split('/');
    for (let i = parts.length; i > 0; i -= 1) { const found = find(parts.slice(0, i).join('/')); if (found !== undefined) return found; }
    return undefined;
  };
  const row = (path: string) => { const at = relative(path); return rows.get(at) ?? above(at, (part) => { const found = rows.get(part); return found?.work === '?' ? found : undefined; }); };
  return {
    row, letter: (path) => { const found = row(path); return found ? letterOf(found) : ''; },
    inside: (folder) => folders.has(relative(folder)), ignored: (path) => above(relative(path), (part) => (ignored.has(part) ? true : undefined)) ?? false,
  };
}

/** The rows as they stand below each other: folders first, as the PC sorts them. */
export function rowsOf(root: string, folders: Folders, open: ReadonlySet<string>, join: (folder: string, name: string) => string, marks: Marks): Row[] {
  const rows: Row[] = [];
  const add = (folder: string, deep: number): void => {
    for (const entry of folders.get(folder) ?? []) {
      if (deep === 0 && entry.name === '.git') continue;
      const item = { ...entry, path: join(folder, entry.name) };
      const isFolder = entry.type === 'dir' || folders.has(item.path);          // a link turns out to be a folder when he opens it
      const letter = marks.letter(item.path);
      const row: Row = { item, deep, mark: letter || (isFolder && marks.inside(item.path) ? '•' : ''), pale: marks.ignored(item.path) };
      if (isFolder) { row.open = open.has(item.path); row.waits = row.open && !folders.get(item.path); }
      rows.push(row);
      if (row.open) add(item.path, deep + 1);
    }
  };
  add(root, 0);
  return rows;
}

const SAYS: Record<string, string> = { M: 'changed', A: 'added', D: 'deleted', R: 'renamed', C: 'copied', T: 'of another kind', U: 'in conflict', '?': 'new, not added yet', '•': 'with changes inside' };
export const saysOf = (mark: string): string => SAYS[mark] ?? '';
