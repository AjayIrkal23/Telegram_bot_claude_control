import type { Found } from '../types/term.ts';

/** Every place of `query` in the lines, from the top. */
export function find(lines: string[], query: string, exact: boolean): Found[] {
  if (!query) return [];
  const wanted = exact ? query : query.toLowerCase();
  const found: Found[] = [];
  lines.forEach((line, number) => {
    const lower = exact ? line : line.toLowerCase();
    // A few letters (İ) change their length in small print; there the place would be wrong, so the line is taken as it is.
    const text = lower.length === line.length ? lower : line;
    for (let at = text.indexOf(wanted); at >= 0; at = text.indexOf(wanted, at + wanted.length)) found.push({ line: number, from: at, to: at + wanted.length });
  });
  return found;
}

/** Where the history stands sideways for a hit from `start` to `end`: at its left edge if the hit fits there, where it is if the hit shows, else just so far. */
export function aside(now: number, width: number, start: number, end: number): number {
  if (end <= width) return 0;
  if (start >= now && end <= now + width) return now;
  return Math.max(0, Math.min(start, end - width));
}

/** Programs that wait for a command. While another one runs in front, the last line is no prompt. */
export const SHELLS = new Set(['zsh', 'bash', 'sh', 'dash', 'fish']);

const MARK = /[❯➜λ$#%>](?= |$)/;
/** With the room in front: vitest and others write ` ❯ ` before their own lines. */
const who = (before: string): string => /^\s*[^\s:/]*/.exec(before)![0];

/**
 * The lines on which he typed a command, found in the text alone, so that nothing in his shell has to change. The last line that is not empty is the
 * prompt that waits now; the others have the same mark and the same name before it (`❯ npm test`, `mercy@mercy:/usr$ ls`). Fewer than two: none.
 */
export function prompts(lines: string[]): number[] {
  const last = lines.findLast((line) => line.trim()) ?? '';
  const at = last.search(MARK);
  if (at < 0) return [];
  const found = lines.flatMap((line, number) => {
    const here = line.search(MARK);
    return here >= 0 && line[here] === last[at] && who(line.slice(0, here)) === who(last.slice(0, at)) ? [number] : [];
  });
  return found.length < 2 ? [] : found;
}
