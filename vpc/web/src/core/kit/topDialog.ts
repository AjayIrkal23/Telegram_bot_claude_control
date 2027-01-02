import { useLayoutEffect, useState } from 'react';

/** The dialog that lies on top. While one is open the browser lets nothing be pressed that does not stand inside it. */
export const topDialog = (): HTMLDialogElement | null => [...document.querySelectorAll<HTMLDialogElement>('dialog[open]')].at(-1) ?? null;

/** The same for a part that has to follow it; it looks only while `on`. */
export function useTopDialog(on: boolean): HTMLDialogElement | null {
  const [top, setTop] = useState<HTMLDialogElement | null>(null);
  useLayoutEffect(() => {
    if (!on) return undefined;
    const look = () => setTop(topDialog());
    look();
    const watcher = new MutationObserver(look);
    watcher.observe(document.body, { childList: true, subtree: true, attributeFilter: ['open'] });
    return () => watcher.disconnect();
  }, [on]);
  return on ? top : null;
}
