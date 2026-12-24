import { at, inTelegram, isSlow, tg } from '../telegram/telegram.ts';

const isDark = (): boolean => (inTelegram ? tg!.colorScheme === 'dark' : window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false);

/** The app wears its own look everywhere (`styles/tokens.css`). Telegram only says dark or light, and its bars and those of the browser get the ground of the page. */
function paint(): void {
  const root = document.documentElement;
  root.dataset.theme = isDark() ? 'dark' : 'light';
  const page = getComputedStyle(root).getPropertyValue('--page').trim() || '#808080';
  if (at('6.9')) tg!.setHeaderColor(page);          // before that it takes only the names of its own colours
  if (at('6.1')) tg!.setBackgroundColor(page);
  if (at('7.10')) tg!.setBottomBarColor(page);
  if (inTelegram) return;
  document.querySelectorAll('meta[name="theme-color"]').forEach((meta) => {
    meta.removeAttribute('media');
    meta.setAttribute('content', page);
  });
}

export function startTheme(): void {
  if (isSlow()) document.documentElement.dataset.slow = '';
  paint();
  if (inTelegram) tg!.onEvent('themeChanged', paint);
  else window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener('change', paint);
}
