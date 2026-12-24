import { useCallback, useEffect, useState } from 'react';
import { inTelegram, tg, useBackButton } from '../../../core/index.ts';

type KeyboardLock = { lock?: () => Promise<void>; unlock?: () => void };
const keyboard = (): KeyboardLock | undefined => (navigator as Navigator & { keyboard?: KeyboardLock }).keyboard;
const telegramCan = (): boolean => inTelegram && Boolean(tg?.isVersionAtLeast('8.0'));

/**
 * The whole display for the picture. The page covers its own bars in every client; the browser or Telegram gives the rest where it can. In Chrome and
 * Edge outside Telegram the PC then gets every key, also Alt+Tab and Ctrl+W, until Escape is held.
 */
export function useFull(): [boolean, (on: boolean) => void] {
  const [full, setFull] = useState(false);
  const turn = useCallback((on: boolean) => {
    setFull(on);
    if (inTelegram) {
      if (telegramCan()) { if (on) tg!.requestFullscreen(); else tg!.exitFullscreen(); }
      return;
    }
    if (on) {
      document.documentElement.requestFullscreen?.().then(() => keyboard()?.lock?.()).catch(() => {});        // an iPhone has no such thing: the page covers itself
    } else if (document.fullscreenElement) {
      keyboard()?.unlock?.();
      document.exitFullscreen().catch(() => {});
    }
  }, []);

  useEffect(() => {
    if (!full) return undefined;
    const left = () => { if (!document.fullscreenElement) setFull(false); };
    const leftTelegram = () => { if (!tg?.isFullscreen) setFull(false); };
    document.addEventListener('fullscreenchange', left);
    if (telegramCan()) tg!.onEvent('fullscreenChanged', leftTelegram);
    return () => {
      document.removeEventListener('fullscreenchange', left);
      if (telegramCan()) tg!.offEvent('fullscreenChanged', leftTelegram);
    };
  }, [full]);
  useEffect(() => () => {                                             // he goes to another page
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    if (telegramCan() && tg!.isFullscreen) tg!.exitFullscreen();
  }, []);
  useBackButton(full ? () => turn(false) : null);
  return [full, turn];
}
