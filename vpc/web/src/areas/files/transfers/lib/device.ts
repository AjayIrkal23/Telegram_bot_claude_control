import { inTelegram, isPhone } from '../../../../core/index.ts';

/** What not every device can do, in one place, so that a test can take it away or put it there. */
export const canShare = (files: File[]): boolean => {
  try { return typeof navigator.share === 'function' && navigator.canShare?.({ files }) === true; } catch { return false; }
};
export const share = (files: File[]): Promise<void> => navigator.share({ files });

/** Telegram's window on a phone shows its own chooser, which knows no folders. */
export const canPickFolder = (): boolean => !(inTelegram && isPhone) && 'webkitdirectory' in HTMLInputElement.prototype;
export const hasCamera = (): boolean => isPhone;

export const canStayAwake = (): boolean => 'wakeLock' in navigator;
let lock: Promise<WakeLockSentinel | null> | null = null;

/** Keeps the screen on, or lets it go dark again. The browser takes its word back whenever the page is hidden: then it is asked anew. */
export function stayAwake(on: boolean): void {
  if (!canStayAwake() || on === (lock !== null)) return;
  if (!on) {
    void lock!.then((held) => held?.release().catch(() => {}));
    lock = null;
    return;
  }
  const mine: Promise<WakeLockSentinel | null> = navigator.wakeLock.request('screen').then((held) => {
    held.addEventListener('release', () => { if (lock === mine) lock = null; }, { once: true });
    return held;
  }, () => { if (lock === mine) lock = null; return null; });
  lock = mine;
}
