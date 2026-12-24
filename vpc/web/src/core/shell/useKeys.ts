import { useEffect } from 'react';
import { lockEverything } from '../act/lockAll.ts';
import { openSearch } from '../search/open.ts';
import { getLinks } from '../state/app.ts';
import { back, currentPath, go } from '../state/nav.ts';
import type { SystemWords } from '../types/system.ts';

export const shortcuts = ({ terminal }: SystemWords): [string, string][] => [
  ['Ctrl K or /', 'Search'], ['1, 2', 'The same page of the first or second PC'], ['g then o s t f c', `Overview, Screen, ${terminal}, Files, Settings`],
  ['g then h', 'Your PCs'], ['Esc or Alt ←', 'Back'], ['Shift L', 'Lock everything'], ['?', 'This list'],
];

const TAB_KEYS: Record<string, string> = { o: 'overview', s: 'screen', t: 'terminal', f: 'files', c: 'settings' };
const G_MS = 1500;

/** Keys that go to the PC (terminal, live screen) or into a field are none of ours: those pages mark their box with `data-keys="pc"`. */
const taken = (target: EventTarget | null): boolean =>
  target instanceof Element && Boolean(target.closest('input, textarea, select, [contenteditable], [data-keys="pc"], dialog'));

export function useKeys(): void {
  useEffect(() => {
    let gAt = 0;
    const press = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing) return;
      const toPc = event.target instanceof Element && event.target.closest('[data-keys="pc"]');
      if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'k' && !toPc) {
        event.preventDefault();
        openSearch();
        return;
      }
      if (taken(event.target) || event.ctrlKey || event.metaKey) return;
      const path = currentPath();
      const pc = path[0] ?? getLinks()[0]?.pc.name;
      const after = Date.now() - gAt < G_MS;
      gAt = 0;
      if (after && event.key === 'h') go([]);
      else if (after && TAB_KEYS[event.key]) go([pc, TAB_KEYS[event.key]]);
      else if (event.key === 'g') gAt = Date.now();
      else if (event.key === '/') openSearch();
      else if (event.key === '?') go([pc, 'settings', 'app']);
      else if (event.key === 'L' && event.shiftKey) void lockEverything();
      else if (event.key === 'Escape' || (event.altKey && event.key === 'ArrowLeft')) back();
      else if (/^[1-9]$/.test(event.key) && getLinks()[Number(event.key) - 1]) {
        go([getLinks()[Number(event.key) - 1].pc.name, ...(path.length > 1 && path[1] !== 'connect' ? path.slice(1) : ['overview'])]);
      } else return;
      event.preventDefault();
    };
    window.addEventListener('keydown', press);
    return () => window.removeEventListener('keydown', press);
  }, []);
}
