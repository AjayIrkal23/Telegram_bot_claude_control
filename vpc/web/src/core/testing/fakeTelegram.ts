import { readClient } from '../telegram/telegram.ts';
import type { TelegramWebApp } from '../types/telegram.ts';

type Handlers = Record<string, (() => void)[]>;

/** Telegram on a phone, as far as the app uses it. `bio.token` is the one place that it has for a fingerprint token. */
export type FakeTelegram = {
  bio: { token: string; finger: boolean; granted: boolean };
  handlers: Handlers; main: Record<string, unknown>; second: Record<string, unknown>; back: boolean; closing: boolean; swipes: boolean;
  popup: { message: string } | null; answer: (id: string) => void;
};

const AGENT = 'Mozilla/5.0 (Linux; Android 16; Pixel 9) Chrome/159.0 Mobile Safari/537.36 Telegram-Android/13.4 (Google Pixel 9; Android 16; SDK 36; HIGH)';

export function enterTelegram(): FakeTelegram {
  const fake: FakeTelegram = {
    bio: { token: '', finger: true, granted: true }, handlers: {}, main: {}, second: {}, back: false, closing: false, swipes: true, popup: null, answer: () => {},
  };
  const on = (name: string) => (handler: () => void) => { (fake.handlers[name] ??= []).push(handler); };
  const button = (name: 'main' | 'second') => ({
    setParams: (params: object) => { Object.assign(fake[name], params); }, onClick: on(name), showProgress() {}, hideProgress() {},
  });
  const { bio } = fake;
  const app = {
    initData: 'signed', initDataUnsafe: { user: { first_name: 'Ajay' } }, platform: 'android', colorScheme: 'light',
    isVersionAtLeast: () => true, ready() {}, expand() {}, close() {}, onEvent() {}, offEvent() {}, setHeaderColor() {}, setBackgroundColor() {}, setBottomBarColor() {},
    enableClosingConfirmation: () => { fake.closing = true; }, disableClosingConfirmation: () => { fake.closing = false; },
    enableVerticalSwipes: () => { fake.swipes = true; }, disableVerticalSwipes: () => { fake.swipes = false; },
    showPopup: (params: { message: string }, callback: (id: string) => void) => { fake.popup = params; fake.answer = callback; },
    MainButton: button('main'), SecondaryButton: button('second'),
    BackButton: { show: () => { fake.back = true; }, hide: () => { fake.back = false; }, onClick: on('back') },
    HapticFeedback: { impactOccurred() {}, notificationOccurred() {}, selectionChanged() {} },
    BiometricManager: {
      isInited: true, isBiometricAvailable: true, isAccessRequested: true, biometricType: 'finger',
      get isAccessGranted() { return bio.granted; },
      get isBiometricTokenSaved() { return bio.token !== ''; },
      init: (callback?: () => void) => callback?.(), openSettings() {},
      requestAccess: (_: unknown, callback: (granted: boolean) => void) => { bio.granted = true; callback(true); },
      authenticate: (_: unknown, callback: (ok: boolean, token?: string | null) => void) => callback(bio.finger, bio.finger ? bio.token : null),
      updateBiometricToken: (token: string, callback: (applied: boolean) => void) => { bio.token = token; callback(true); },
    },
  };
  window.Telegram = { WebApp: app as unknown as TelegramWebApp };
  Object.defineProperty(navigator, 'userAgent', { value: AGENT, configurable: true });
  readClient();
  return fake;
}

export function leaveTelegram(): void {
  delete window.Telegram;
  delete (navigator as { userAgent?: string }).userAgent;
  readClient();
}
