import { store } from '../state/store.ts';
import { inTelegram, platform } from '../telegram/telegram.ts';

type InstallEvent = Event & { prompt: () => Promise<unknown>; userChoice: Promise<{ outcome: string }> };

let offer: InstallEvent | null = null;
export const canInstall = store(false);

/** The browser offers it once and early, so it is caught when the app starts. */
export function catchInstall(): void {
  window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault();
    offer = event as InstallEvent;
    canInstall.set(true);
  });
  window.addEventListener('appinstalled', () => canInstall.set(false));
}

/** Opens the browser's own question. It takes one offer once; when he says no, the browser makes another when it wants to. */
export async function install(): Promise<void> {
  const mine = offer;
  if (!mine) return;
  offer = null;
  canInstall.set(false);
  await mine.prompt();
  await mine.userChoice;
}

/** Opened as an app of its own, not in a tab. */
export const installed = (): boolean =>
  (window.matchMedia?.('(display-mode: standalone)').matches ?? false) || (navigator as { standalone?: boolean }).standalone === true;

/**
 * How this browser installs the app (ui-shell.md 10.1). `offered`: it asks by itself; `ios`, `mac`: by hand; `menu`: Chrome and its relatives
 * without an offer, because it is installed already or he said no; `inside`: the browser inside another app, Telegram's too; `never`.
 */
export type InstallWay = 'telegram' | 'installed' | 'offered' | 'ios' | 'mac' | 'menu' | 'inside' | 'never';
export function installWay(offered: boolean, agent = navigator.userAgent): InstallWay {
  if (inTelegram) return 'telegram';
  if (installed()) return 'installed';
  if (offered) return 'offered';
  if (/Telegram|; wv\)/.test(agent) || (platform === 'ios' && !/Safari\//.test(agent))) return 'inside';
  if (platform === 'ios') return 'ios';
  if (/Chrome\/|Chromium\//.test(agent)) return 'menu';
  if (/Macintosh/.test(agent) && /Safari\//.test(agent)) return 'mac';
  return /Android/.test(agent) ? 'menu' : 'never';
}
