import type { PcName } from '../types/pc.ts';
import { getLinks } from './app.ts';
import { store } from './store.ts';

/**
 * The last picture of each PC that this page has seen, for Home and for the questions that cost something. It lives in memory only: not in the
 * storage of the device, and not longer than the PC stays unlocked (security.md 1.6).
 */
const pictures = store<Record<PcName, string>>({});

const WIDEST = 640;

export const usePicture = (pc: PcName): string | undefined => pictures.use()[pc];

function put(pc: PcName, url?: string): void {
  const old = pictures.get()[pc];
  if (old) URL.revokeObjectURL(old);
  pictures.set(({ [pc]: _, ...others }) => (url ? { ...others, [pc]: url } : others));
}

const unlocked = (pc: PcName): boolean => getLinks().some((link) => link.pc.name === pc && link.get().unlocked);

/** The live screen gives what it shows now, for example when he leaves it. */
export async function keepPicture(pc: PcName, shown: HTMLCanvasElement): Promise<void> {
  if (!shown.width || !unlocked(pc)) return;
  const small = document.createElement('canvas');
  small.width = Math.min(WIDEST, shown.width);
  small.height = Math.round((shown.height * small.width) / shown.width);
  small.getContext('2d')?.drawImage(shown, 0, 0, small.width, small.height);
  const blob = await new Promise<Blob | null>((done) => { small.toBlob(done, 'image/jpeg', 0.8); });
  if (blob && unlocked(pc)) put(pc, URL.createObjectURL(blob));          // it may have locked meanwhile
}

export function dropPicture(pc: PcName): void {
  if (pictures.get()[pc]) put(pc);
}
