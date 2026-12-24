import { afterEach, expect, test } from 'vitest';
import { browserAndOs, deviceName, isPhone, platform, readClient } from './telegram.ts';

const enter = (agent: string, touchPoints: number) => {
  Object.defineProperty(navigator, 'userAgent', { value: agent, configurable: true });
  Object.defineProperty(navigator, 'maxTouchPoints', { value: touchPoints, configurable: true });
  readClient();
};
const SAFARI = 'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/27.0 Safari/605.1.15';
const MAC = `Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) ${SAFARI}`;

afterEach(() => {
  delete (navigator as { userAgent?: string }).userAgent;
  delete (navigator as { maxTouchPoints?: number }).maxTouchPoints;
  readClient();
});

test.each([
  ['a phone with Android', 'Mozilla/5.0 (Linux; Android 16; Pixel 9) AppleWebKit/537.36 Chrome/159.0.0.0 Mobile Safari/537.36', 5, 'android', 'chrome', 'android', 'Chrome on Android'],
  ['an iPhone', `Mozilla/5.0 (iPhone; CPU iPhone OS 27_0 like Mac OS X) ${SAFARI}`, 5, 'ios', 'safari', 'ios', 'Safari on iPhone or iPad'],
  ['an iPad that calls itself a Mac', MAC, 5, 'ios', 'safari', 'ios', 'Safari on iPhone or iPad'],
  ['a Mac', MAC, 0, 'browser', 'safari', 'macos', 'Safari on macOS'],
  ['a computer with a touch screen', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/159.0.0.0 Safari/537.36 Edg/159.0.0.0', 10, 'browser', 'edge', 'windows', 'Edge on Windows'],
])('%s tells the PC in the browser too what it is', (_, agent, touchPoints, wanted, browser, os, name) => {
  enter(agent, touchPoints);
  expect(platform).toBe(wanted);
  expect(isPhone).toBe(wanted !== 'browser');
  expect(browserAndOs()).toEqual({ browser, os });
  expect(deviceName()).toBe(name);
});
