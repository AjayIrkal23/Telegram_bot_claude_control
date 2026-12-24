import { useState } from 'react';
import { useAct } from '../../../core/index.ts';
import { useLinkState, usePc } from '../../../core/state/hooks.ts';
import { getAreas } from '../../../core/state/app.ts';
import { setPref, usePref } from '../../../core/state/prefs.ts';
import { store } from '../../../core/state/store.ts';
import { EVERYWHERE, placeFor, readCommands } from '../commands/commands.ts';
import { readPages, type Pages } from '../keys/keys.ts';
import type { Command } from '../types/term.ts';

/** What of this area is kept, and where. The one file here that reaches past `core/index.ts`: `prefs` and the loaded areas are not in it (yet). */

// for all his devices, on every PC

export function useKeyRow(): [Pages, (pages: Pages | null) => void] {
  return [readPages(usePref('term.keys', null)), (pages) => setPref('term.keys', pages)];
}

// on one PC, because a command belongs to a folder there

const changed = store<Record<string, Command[]>>({});

const parse = (value: unknown): unknown => { if (typeof value !== 'string') return value; try { return JSON.parse(value); } catch { return null; } };

export function useCommands(place: string | null): [Command[], (next: Command[]) => Promise<void>] {
  const { name } = usePc();
  const act = useAct();
  const kept = (useLinkState().ready?.prefs ?? {}) as Record<string, unknown>;
  const here = changed.use()[`${name} ${place}`];
  const list = here ?? readCommands(parse(place ? kept[place] : null));
  const save = async (next: Command[]) => {
    if (!place) return;
    await act('vpc.prefs.set', { key: place, value: JSON.stringify(next.length ? next : null) });
    changed.set((old) => ({ ...old, [`${name} ${place}`]: next }));
  };
  return [list, save];
}
export { EVERYWHERE, placeFor };

// on this device

const FONT = 'vpc-term:font';
export const FONTS = { least: 8, most: 24 };

/** In pixels. Without a choice of his it is the designer's `--term-size` (rem or px), and follows the size of type that he has set in his browser. */
export function usualFont(touch: boolean): number {
  const style = getComputedStyle(document.documentElement);
  const root = parseFloat(style.fontSize) || 16;
  const [, said, unit] = /^([\d.]+)(rem|px)$/.exec(style.getPropertyValue('--term-size').trim()) ?? [];
  const px = said ? Number(said) * (unit === 'rem' ? root : 1) : root * (touch ? 0.8125 : 0.875);
  return Math.min(FONTS.most, Math.max(FONTS.least, Math.round(px)));
}
export function useFont(touch: boolean): [number, (px: number) => void] {
  const [font, setFont] = useState(() => {
    const kept = Number(localStorage.getItem(FONT));
    return kept >= FONTS.least && kept <= FONTS.most ? kept : usualFont(touch);
  });
  return [font, (px) => {
    const next = Math.min(FONTS.most, Math.max(FONTS.least, Math.round(px)));
    setFont(next);
    try { localStorage.setItem(FONT, String(next)); } catch { /* it holds until he leaves */ }
  }];
}

/** Another tab takes the place of the present page, so that Back does not go through all of them. */
export { replace } from '../../../core/state/nav.ts';

/** Whether the editor is part of this app (package P20). */
export const hasEditor = (): boolean => getAreas().some(({ id }) => id === 'code');
