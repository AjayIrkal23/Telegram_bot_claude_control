import { keep } from '../../../core/index.ts';
import type { Place, TermRow } from '../types/term.ts';

/** How his terminals stand on this computer, kept in `keep` for each PC. The terminals themselves are the PC's: a tab for each that is there. */
export type Desk = {
  active: string | null;
  /** Sessions of Claude that he opened as a terminal: they are in no list of terminals. */
  extra: string[];
  /** `other` null: he is choosing which one stands beside. `part`: how much the first one takes. */
  split: { way: 'beside' | 'below'; part: number; other: Place | null } | null;
  list: boolean;
};
const USUAL: Desk = { active: null, extra: [], split: null, list: false };
export const LEAST = 0.2;

const place = (pc: string): string => `vpc-term:${pc}`;
const isPlace = (one: any): one is Place => typeof one?.pc === 'string' && typeof one?.id === 'string';

export function readDesk(pc: string): Desk {
  try {
    const { active, extra, split, list } = JSON.parse(keep.getItem(place(pc)) ?? '{}');
    const part = Number(split?.part);
    return {
      active: typeof active === 'string' ? active : null,
      extra: Array.isArray(extra) ? extra.filter((id) => /^c[0-9a-f]{10}$/.test(id)).slice(0, 8) : [],
      split: split && { way: split.way === 'below' ? 'below' : 'beside', part: part >= LEAST && part <= 1 - LEAST ? part : 0.5, other: isPlace(split.other) ? split.other : null },
      list: list === true,
    };
  } catch { return USUAL; }
}
export function keepDesk(pc: string, desk: Desk): void {
  try { keep.setItem(place(pc), JSON.stringify(desk)); } catch { /* it holds until he leaves */ }
}

/** The tab that stands `step` further, round and round. */
export function neighbour(ids: string[], now: string | null, step: 1 | -1): string | null {
  if (!ids.length) return null;
  const at = ids.indexOf(now ?? '');
  return at < 0 ? ids[0] : ids[(at + step + ids.length) % ids.length];
}

/** Puts a terminal in front that an address or another page names. The desk that opens next finds it there. */
export function bring(pc: string, id: string): void {
  const desk = readDesk(pc);
  const more = id.startsWith('c') && !desk.extra.includes(id);
  keepDesk(pc, { ...desk, active: id, extra: more ? [...desk.extra, id] : desk.extra });
}

/** Which terminal is in front: the one of last time, else the newest. */
export function front(rows: TermRow[], extra: string[], before: string | null): string | null {
  const there = [...rows.map(({ id }) => id), ...extra];
  return before && there.includes(before) ? before : rows.at(-1)?.id ?? extra.at(-1) ?? null;
}
