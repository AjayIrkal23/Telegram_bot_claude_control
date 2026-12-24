import { afterEach, expect, test, vi } from 'vitest';
import tokens from '../../styles/tokens.css?raw';
import { enterTelegram, leaveTelegram } from '../testing/fakeTelegram.ts';
import { startTheme } from './theme.ts';
import { startView } from './view.ts';

const { style } = document.documentElement;

afterEach(() => { leaveTelegram(); style.cssText = ''; vi.unstubAllGlobals(); });

test('a browser keeps the colours of tokens.css: nothing is written over them', () => {
  startTheme();
  expect(style.cssText).toBe('');
});

test('Telegram only says dark or light: the page keeps its own colours, and Telegram\'s bars get them', () => {
  const sheet = document.head.appendChild(document.createElement('style'));
  sheet.textContent = tokens;
  enterTelegram();
  const bars = { setHeaderColor: vi.fn(), setBackgroundColor: vi.fn(), setBottomBarColor: vi.fn() };
  const app = Object.assign(window.Telegram!.WebApp!, bars, { themeParams: { bg_color: '#17212b', secondary_bg_color: '#0e1621', header_bg_color: '#17212b' } });
  const [light, dark] = [/:root \{.*?--page: (#[0-9a-f]{6});/s, /data-theme='dark'\] \{.*?--page: (#[0-9a-f]{6});/s].map((rule) => rule.exec(tokens)![1]);
  for (const [colorScheme, page] of [['light', light], ['dark', dark]] as const) {
    app.colorScheme = colorScheme;
    startTheme();
    expect(document.documentElement.dataset.theme).toBe(colorScheme);
    for (const bar of Object.values(bars)) expect(bar).toHaveBeenLastCalledWith(page);
  }
  expect(style.cssText).toBe('');
  sheet.remove();
});

test('the dark colours are the same for a dark device and for a dark Telegram on a light one', () => {
  const block = (start: string) => tokens.slice(tokens.indexOf(start) + start.length).split('}')[0].match(/--[\w-]+: [^;]+/g);
  const device = block(':root:not([data-theme=\'light\']) {');
  expect(device).toContainEqual(expect.stringMatching(/^--page: #/));
  expect(block('\n:root[data-theme=\'dark\'] {')).toEqual(device);
});

test('what an iPhone\'s keyboard covers is taken off the page, a bar of the browser or a zoom is not', () => {
  const seen = Object.assign(new EventTarget(), { height: 844, scale: 1 });
  vi.stubGlobal('visualViewport', seen);
  vi.spyOn(document.documentElement, 'clientHeight', 'get').mockReturnValue(844);
  vi.stubGlobal('scrollTo', vi.fn());
  startView();
  const resize = (height: number, scale = 1) => { Object.assign(seen, { height, scale }); seen.dispatchEvent(new Event('resize')); return style.getPropertyValue('--visible'); };
  expect(resize(790)).toBe('');
  expect(resize(422, 2)).toBe('');
  expect(resize(508.4)).toBe('508px');
  expect(style.getPropertyValue('--safe-bottom')).toBe('0px');
  expect(resize(844)).toBe('');
  expect(style.getPropertyValue('--safe-bottom')).toBe('');
});
