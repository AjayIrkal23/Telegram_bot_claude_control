/** "Find file": by parts of the name, in the order in which they are typed. */

export type Match = { name: string; score: number };
const MOST = 200;

/**
 * How well `query` fits, higher is better, or null. Letters count more when they follow each other, begin a word, or stand in the name itself rather than in its folder; a
 * short path wins over a long one.
 */
export function score(path: string, query: string): number | null {
  const [low, looked] = [path.toLowerCase(), query];
  const base = path.lastIndexOf('/') + 1;
  const whole = low.indexOf(looked, base);
  if (whole >= 0) return 1000 - (whole - base) * 2 - path.length / 10 + (whole === base ? 100 : 0) + (low.length - whole === looked.length ? 50 : 0);
  // From the end: the last part of the path is what he means.
  let [at, points, last] = [low.length, 0, -1];
  for (let i = looked.length - 1; i >= 0; i -= 1) {
    at = low.lastIndexOf(looked[i], at - 1);
    if (at < 0) return null;
    if (at >= base) points += 4;
    if (last === at + 1) points += 6;
    if (at === 0 || /[/_.\- ]/.test(low[at - 1]) || (path[at] !== low[at] && path[at - 1] === low[at - 1])) points += 5;
    last = at;
    if (at === 0 && i > 0) return null;
  }
  return points - path.length / 10;
}

/** The best 200. Words are looked for each by itself: "app src" finds src/app.ts. */
export function best(names: string[], text: string): string[] {
  const words = text.trim().toLowerCase().replaceAll('\\', '/').split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const found: Match[] = [];
  for (const name of names) {
    let sum = 0;
    for (const word of words) { const points = score(name, word); if (points === null) { sum = NaN; break; } sum += points; }
    if (!Number.isNaN(sum)) found.push({ name, score: sum });
  }
  return found.sort((a, b) => b.score - a.score || (a.name < b.name ? -1 : 1)).slice(0, MOST).map(({ name }) => name);
}
