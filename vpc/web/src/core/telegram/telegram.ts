import type { TelegramWebApp } from '../types/telegram.ts';
import type { Platform } from '../types/wire.ts';

/** Telegram's object, only at the Telegram door. Everything that needs it asks `inTelegram` or `at(version)` first. */
export let tg: TelegramWebApp | undefined;
export let inTelegram = false;
export let platform: Platform = 'browser';
export let isPhone = false;

const TELEGRAM_PLATFORMS: Record<string, Platform> = {
  android: 'android', android_x: 'android', ios: 'ios', weba: 'weba', web: 'webk', webk: 'webk',
};

/** A phone or tablet is one in every client; an iPad that calls itself a Mac shows itself by its touch points. */
function findPlatform(agent: string, touchPoints: number, telegram?: TelegramWebApp): Platform {
  if (/Android/i.test(agent)) return 'android';
  if (/iPhone|iPad|iPod/i.test(agent) || (/Macintosh/i.test(agent) && touchPoints > 1)) return 'ios';
  return telegram?.initData ? TELEGRAM_PLATFORMS[telegram.platform] ?? 'tdesktop' : 'browser';
}

/** Read once when the app loads, and again by tests that set another client. */
export function readClient(): void {
  tg = window.Telegram?.WebApp;
  inTelegram = Boolean(tg?.initData);
  platform = findPlatform(navigator.userAgent, navigator.maxTouchPoints ?? 0, tg);
  isPhone = platform === 'android' || platform === 'ios';
}
readClient();

export const at = (version: string): boolean => inTelegram && Boolean(tg?.isVersionAtLeast(version));

/** An Android phone that Telegram calls slow gets no blur and no transitions. */
export const isSlow = (): boolean => /Telegram-Android.*\bLOW\b/.test(navigator.userAgent);

/** The name and system of a browser, as contracts 5.3 list them. */
export function browserAndOs(agent = navigator.userAgent): { browser: string; os: string } {
  const browser = /Edg/.test(agent) ? 'edge' : /Firefox|FxiOS/.test(agent) ? 'firefox'
    : /Chrome|CriOS|Chromium/.test(agent) ? 'chrome' : /Safari/.test(agent) ? 'safari' : 'other';
  const os = platform === 'android' || platform === 'ios' ? platform : /Windows/.test(agent) ? 'windows'
    : /Mac OS/.test(agent) ? 'macos' : /Linux|X11/.test(agent) ? 'linux' : 'other';
  return { browser, os };
}

const NAMES: Record<string, string> = {
  edge: 'Edge', firefox: 'Firefox', chrome: 'Chrome', safari: 'Safari', windows: 'Windows', macos: 'macOS', linux: 'Linux',
  android: 'Android', ios: 'iPhone or iPad',
};

/** What this device is called until he gives it a name of his own. */
export function deviceName(): string {
  const first = tg?.initDataUnsafe?.user?.first_name;
  if (inTelegram && first) return `${first}'s ${isPhone ? 'phone' : 'Telegram'}`;
  const { browser, os } = browserAndOs();
  return `${NAMES[browser] ?? 'Browser'} on ${NAMES[os] ?? 'a computer'}`;
}

/** Opens an address outside the app; only http(s). */
export function openOutside(address: string): void {
  if (!/^https?:\/\//.test(address)) return;
  if (at('6.1')) tg!.openLink(address);
  else window.open(address, '_blank', 'noopener');
}

/**
 * A file from a PC goes to this device: the browser or Telegram saves it and shows how far it is. `press` clicks the link, for one who
 * must know that this click does not leave the app.
 */
export function saveFile(address: string, name: string, press: (click: () => void) => void = (click) => click()): void {
  if (tg?.initData && tg.isVersionAtLeast('8.0')) { tg.downloadFile({ url: address, file_name: name }); return; }
  const link = Object.assign(document.createElement('a'), { href: address, download: name, rel: 'noopener' });
  document.body.append(link);
  press(() => link.click());
  link.remove();
}

/** Back to the chat with the bot. */
export function openChat(bot: string): void {
  if (inTelegram) tg!.close();
  else openOutside(`https://t.me/${bot}`);
}
