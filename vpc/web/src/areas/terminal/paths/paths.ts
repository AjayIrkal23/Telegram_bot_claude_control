import type { SystemWords } from '../../../core/index.ts';
import type { PathLink } from '../types/term.ts';

/** A whole path between quotes may have spaces in it; else a word ends at a space or a bracket. */
const WORD = /(["'])((?:~|\.{1,2})?\/[^"']+|[A-Za-z]:[\\/][^"']+)\1|[^\s"'`()[\]{}<>|=,;]+/g;
const ADDRESS = /^[a-z][a-z0-9+.-]+:\/\//i;
/** `:12` or `:12:7` at the end, as compilers and tests write it. */
const AT = /:(\d{1,7})(?::(\d{1,5}))?:?$/;
/** `(12,7)` right behind it, as TypeScript does; `", line 12`, as Python does. */
const BEHIND = /^(?:\((\d{1,7})(?:,(\d{1,5}))?\)|["'], line (\d{1,7}))/;
/** A name of any script (his are also Kannada and Russian) with an ending in Latin letters. */
const NAMED = /[\p{L}_][\p{L}\p{M}\p{N}_@+-]*\.[A-Za-z]\w{0,9}$/u;

/**
 * What in a line of output looks like a file: `src/app.ts:42:7`, `./x.py`, `/etc/hosts`, `app.ts:10`. A plain name counts only with a line behind it,
 * else every sentence would be full of links. Whether it is there, the PC says when he taps it.
 */
export function findPaths(text: string, windows = false): PathLink[] {
  const found: PathLink[] = [];
  for (const { 0: word, 2: quoted, index: start } of text.matchAll(WORD)) {
    if (ADDRESS.test(word)) continue;
    const index = quoted ? start + 1 : start;
    let path = quoted ?? word.replace(/[.:!?*]+$/, '');
    const own = AT.exec(path);
    if (own) path = path.slice(0, own.index);
    const behind = own ? null : BEHIND.exec(text.slice(index + path.length));
    const line = Number(own?.[1] ?? behind?.[1] ?? behind?.[3] ?? 0) || undefined;
    const column = Number(own?.[2] ?? behind?.[2] ?? 0) || undefined;
    const inFolder = windows ? /^[A-Za-z]:[\\/]|\\/.test(path) : path.includes('/');
    // "and/or", "//", "12/24" and a lone slash are no files.
    const looks = inFolder ? /^(~|\.{1,2})?\/[^/]|^[A-Za-z]:[\\/]./.test(path) || (/[\p{L}_]/u.test(path) && (Boolean(line) || NAMED.test(path) || /\/.*\//.test(path)))
      : Boolean(line) && NAMED.test(path);
    if (looks) found.push({ from: index, to: index + path.length + (own?.[0].replace(/:$/, '').length ?? 0), path, line, column });
  }
  return found;
}

/** As the lists write a folder: `~` for his home folder. Without knowing that folder, the whole path. */
export const shortened = (folder: string, home = ''): string =>
  (home && folder.startsWith(home) && /^$|^[\\/]/.test(folder.slice(home.length)) ? `~${folder.slice(home.length)}` : folder);

/** The whole path: from the top, from his home folder, or from the folder that the terminal is in. */
export function whole(path: string, folder: string, home: string, system: SystemWords): string {
  const { path: paths } = system;
  const start = paths.isAbsolute(path) ? '' : /^~(?=[\\/]|$)/.test(path) ? home : folder;
  const rest = start === home && path.startsWith('~') ? path.slice(1) : path;
  const steps = (start ? paths.join(start, rest.replace(/^[\\/]+/, '')) : rest);
  const parts = paths.parts(steps);
  const kept: string[] = [];
  for (const { name } of parts.slice(1)) {
    if (name === '..') kept.pop();
    else if (name !== '.') kept.push(name);
  }
  return kept.reduce((at, name) => paths.join(at, name), parts[0]?.path ?? '');
}
