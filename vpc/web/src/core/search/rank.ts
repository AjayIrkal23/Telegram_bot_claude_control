import type { IconType } from '../types/area.ts';

export type Kind = 'settings' | 'actions' | 'apps' | 'files';

/** One thing that can be found: what it is called, where it stands, and where it leads. */
export type Item = {
  key: string; pc: string; kind: Kind; label: string; words: string;
  /** "Settings › Network › Wi-Fi" */
  trail: string; path: string[]; icon?: IconType;
  /** Why this PC does not have it. */
  absent?: string | null;
  /** The panel and row of a setting, whose value and switch stand beside it. */
  row?: { panel: string; id: string };
};

const NONE = 9;

/** Letter after letter, in order: "wfi" finds Wi-Fi. Only the first letters of words may start it, or everything fits everything. */
function subsequence(text: string, query: string): boolean {
  let at = 0;
  for (const char of text) if (char === query[at]) at += 1;
  return at === query.length && text.split(/\W+/).some((word) => word.startsWith(query[0]));
}

const plain = (text: string) => text.toLowerCase().normalize('NFKD').replace(/\p{M}/gu, '');

/** 0 exact, 1 prefix, 2 a word of it, 3 all words somewhere, 4 letters in order, 9 not at all. */
function rankOf(item: Item, query: string): number {
  const label = plain(item.label);
  const words = plain(item.words);
  if (label === query) return 0;
  if (label.startsWith(query)) return 1;
  const all = `${label} ${words}`;
  const starts = (part: string) => all.split(/[^\p{L}\p{N}]+/u).some((word) => word.startsWith(part));
  if (starts(query) || all.includes(` ${query}`)) return 2;
  const parts = query.split(/\s+/).filter(Boolean);
  if (parts.length > 1 && parts.every(starts)) return 3;
  return query.length > 1 && subsequence(label, query.replace(/\W/g, '')) ? 4 : NONE;
}

/** Exact, prefix, word, subsequence, then how often he used it. */
export function search(items: Item[], text: string, uses: Record<string, number>, limit = 40): Item[] {
  const query = plain(text.trim());
  if (!query) return [];
  return items.map((item, i) => ({ item, i, rank: rankOf(item, query), used: uses[item.key] ?? 0 }))
    .filter(({ rank }) => rank < NONE)
    .sort((a, b) => a.rank - b.rank || b.used - a.used || Number(Boolean(a.item.absent)) - Number(Boolean(b.item.absent)) || a.i - b.i)
    .slice(0, limit).map(({ item }) => item);
}
