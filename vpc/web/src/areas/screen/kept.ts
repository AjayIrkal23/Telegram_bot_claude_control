import { useState } from 'react';
import { keep } from '../../core/index.ts';
import type { Kept } from './types/view.ts';

/** What he has set on this device (the core's `keep`), for each PC: a phone and a computer want different things, so it does not go to the PC. */
const USUAL: Kept = { monitor: null, mode: 'trackpad', quality: 'auto', cmdIsCtrl: true, upright: null, sideways: null, whole: false, panel: null };

const place = (pc: string): string => `vpc-screen:${pc}`;

const number = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null);

export function readKept(pc: string): Kept {
  try {
    const found = JSON.parse(keep.getItem(place(pc)) ?? '{}') as Partial<Kept>;
    return {
      monitor: typeof found.monitor === 'string' ? found.monitor : null,
      mode: found.mode === 'touch' ? 'touch' : 'trackpad',
      quality: found.quality === 'sharp' || found.quality === 'smooth' ? found.quality : 'auto',
      cmdIsCtrl: found.cmdIsCtrl !== false,
      upright: number(found.upright), sideways: number(found.sideways), whole: found.whole === true, panel: number(found.panel),
    };
  } catch {
    return USUAL;
  }
}

export function useKept(pc: string): [Kept, (patch: Partial<Kept>) => void] {
  const [kept, setKept] = useState(() => readKept(pc));
  const change = (patch: Partial<Kept>) => {
    setKept((old) => ({ ...old, ...patch }));
    try { keep.setItem(place(pc), JSON.stringify({ ...readKept(pc), ...patch })); } catch { /* a browser that keeps nothing: it holds until he leaves */ }
  };
  return [kept, change];
}
