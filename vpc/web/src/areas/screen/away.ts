import { tg } from '../../core/index.ts';

/**
 * Tells when nobody can see the app any more, and when he is back: the page is hidden, the phone rings, Telegram has put its window away. Every
 * source is asked, because each client says it in another way; the same news twice is one. Who starts to listen while nobody looks hears it at once.
 */
export function onAway(listener: (away: boolean) => void): () => void {
  let active = true;
  let last = document.visibilityState === 'hidden';
  const look = () => {
    const now = !active || document.visibilityState === 'hidden';
    if (now === last) return;
    last = now;
    listener(now);
  };
  const on = () => { active = true; look(); };
  const off = () => { active = false; look(); };
  document.addEventListener('visibilitychange', look);
  window.addEventListener('pagehide', off);
  window.addEventListener('pageshow', on);
  tg?.onEvent('activated', on);
  tg?.onEvent('deactivated', off);
  if (last) listener(true);
  return () => {
    document.removeEventListener('visibilitychange', look);
    window.removeEventListener('pagehide', off);
    window.removeEventListener('pageshow', on);
    tg?.offEvent('activated', on);
    tg?.offEvent('deactivated', off);
  };
}

export const isAway = (): boolean => document.visibilityState === 'hidden';
