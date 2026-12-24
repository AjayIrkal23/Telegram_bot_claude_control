import { mix } from '../lib/color.ts';
import { at, inTelegram, isSlow, tg } from '../telegram/telegram.ts';
import type { Pc } from '../types/pc.ts';

let shownPc: Pc | null = null;

const isDark = (): boolean => (inTelegram ? tg!.colorScheme === 'dark' : window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false);

/** The app wears its own look everywhere (`styles/tokens.css`). Telegram only says dark or light, and gets the app's colours for its bars. */
function paint(): void {
  const root = document.documentElement;
  const dark = isDark();
  root.dataset.theme = dark ? 'dark' : 'light';
  const page = getComputedStyle(root).getPropertyValue('--page').trim() || '#808080';
  // The bar above the page says too which PC it is: Telegram's header, or the browser's.
  const header = shownPc ? mix(page, shownPc.line.fill, dark ? 0.24 : 0.14) : page;
  if (at('6.9')) tg!.setHeaderColor(header);          // before that it takes only the names of its own colours
  if (at('6.1')) tg!.setBackgroundColor(page);
  if (at('7.10')) tg!.setBottomBarColor(page);
  if (inTelegram) return;
  document.querySelectorAll('meta[name="theme-color"]').forEach((meta) => {
    meta.removeAttribute('media');
    meta.setAttribute('content', header);
  });
}

export function tintFor(pc: Pc | null): void {
  shownPc = pc;
  paint();
}

export function startTheme(): void {
  if (isSlow()) document.documentElement.dataset.slow = '';
  paint();
  if (inTelegram) tg!.onEvent('themeChanged', paint);
  else window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener('change', paint);
}
