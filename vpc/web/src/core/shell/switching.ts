import { getLinks } from '../state/app.ts';
import type { LinkState } from '../types/link.ts';
import type { PcName } from '../types/pc.ts';

/** The page of `path` on another PC, without the thing that only this one has: its terminal, its folder, its container. */
export function samePage(name: PcName, path: string[]): string[] {
  const [own, tab, id] = path;
  if (!tab || tab === 'connect') return [name, 'overview'];
  if (own === name) return path;
  const isThing = tab === 'terminal' || tab === 'screen' || (tab === 'files' && path.length > 3);
  return id && !isThing ? [name, tab, id] : [name, tab];
}

const BEST: LinkState['state'][][] = [['ready', 'locked'], ['connecting', 'offline']];

/** Whose page opens where none is chosen: the first PC that is connected, not one that does not know this device. */
export function firstPc(): PcName | undefined {
  const links = getLinks();
  const found = BEST.map((states) => links.find((link) => states.includes(link.get().state))).find(Boolean);
  return (found ?? links[0])?.pc.name;
}
