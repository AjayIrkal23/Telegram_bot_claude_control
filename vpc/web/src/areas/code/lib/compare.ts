import { Change, diff, type DiffConfig } from '@codemirror/merge';

/** A line stands for one UTF-16 sign. Halves of a pair are left out, because the library never cuts between two of them. */
const PAIRS = 0xd800;
const signOf = (nth: number): string => String.fromCharCode(nth < PAIRS ? nth : nth + 0x800);
const MOST_SIGNS = 0x10000 - 0x800;
/** Inside a changed piece, sign by sign. */
const FINE = 2000;

/**
 * What is different between two texts. The library compares sign by sign, and in a text of more than 16,000 signs it gives up at once, unless one unchanged stretch is about
 * half as long as the whole: five changed lines in a long file made everything between the first and the last count as changed. So the lines are compared first, and
 * the signs only inside what is left.
 */
export function compare(a: string, b: string, mostMs: number): readonly Change[] {
  const end = performance.now() + mostMs;
  const signs = new Map<string, string>();
  const read = (text: string) => {
    const at = [0];
    let all = '';
    for (const line of text.split('\n')) {
      let sign = signs.get(line);
      if (!sign) signs.set(line, sign = signOf(signs.size));
      all += sign;
      at.push(at[at.length - 1] + line.length + 1);
    }
    return { all, at };
  };
  const [was, is] = [read(a), read(b)];
  if (signs.size > MOST_SIGNS) return diff(a, b, { scanLimit: FINE, timeout: mostMs });
  const found: Change[] = [];
  for (const { fromA, toA, fromB, toB } of diff(was.all, is.all, { timeout: mostMs })) {
    // Behind the last line stands no line feed: a piece that reaches the end takes the one before it instead.
    const last = toA === was.all.length ? 1 : 0;
    const before = fromA && last;
    const [startA, startB] = [was.at[fromA] - before, is.at[fromB] - before];
    const [oldPart, newPart] = [a.slice(startA, was.at[toA] - last), b.slice(startB, is.at[toB] - last)];
    for (const one of diff(oldPart, newPart, { scanLimit: FINE, timeout: Math.max(1, end - performance.now()) })) {
      found.push(new Change(one.fromA + startA, one.toA + startA, one.fromB + startB, one.toB + startB));
    }
  }
  return found;
}

/** For the library's own views: `mostMs` is how long it may look for the smallest difference before it takes a larger one. */
export const within = (mostMs: number): DiffConfig => ({ override: (a, b) => compare(a, b, mostMs) });
