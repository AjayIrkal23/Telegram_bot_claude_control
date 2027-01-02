// The live screen in scenarios 6 and 24: what the fake child of the screen got, and a finger that drags.
import type { Page } from '@playwright/test';
import { existsSync, readFileSync } from 'node:fs';
import { expect, type World } from '../world.ts';

export type Told = { t?: string; x?: number; y?: number; [key: string]: unknown };

const all = (world: World, pc: string): Told[] => {
  const log = world.about.pcs[pc].screen_log;
  return existsSync(log) ? readFileSync(log, 'utf8').split('\n').filter(Boolean).map((line) => JSON.parse(line) as Told) : [];
};

/** What the child was told from now on, without the acknowledgements of pictures. */
export function heard(world: World, pc = 'mercy') {
  const from = all(world, pc).length;
  return (...kinds: string[]) => all(world, pc).slice(from).filter(({ t }) => t !== 'ack' && (!kinds.length || kinds.includes(t ?? '')));
}

/** What the area gave the child at its start, the newest one. */
export const config = (world: World, pc = 'mercy') => all(world, pc).filter(({ t }) => t === 'config').at(-1);

export const picture = (page: Page, pc = 'mercy') => page.getByRole('img', { name: new RegExp(`of ${pc}, live$`) });

/** The pictures of the fake child (64×36, one grey) are on the canvas. */
export async function drawn(page: Page, pc = 'mercy') {
  const canvas = picture(page, pc);
  await expect.poll(() => canvas.evaluate((one: HTMLCanvasElement) => `${one.width}x${one.height}`)).toBe('64x36');
  const [red, green, blue] = await canvas.evaluate((one: HTMLCanvasElement) => [...one.getContext('2d')!.getImageData(32, 18, 1, 1).data]);
  expect(Math.max(red, green, blue) - Math.min(red, green, blue)).toBeLessThan(8);
  expect(red).toBeGreaterThan(40);                               // a canvas that was never drawn on is black
}

export type At = { x: number; y: number };

/** One finger from the first place through the others, as a phone says it; it rests `rest` ms at each of them. */
export async function swipe(page: Page, [from, ...path]: At[], rest = 0) {
  const cdp = await page.context().newCDPSession(page);
  const touch = (type: 'touchStart' | 'touchMove' | 'touchEnd', at?: At) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: at ? [at] : [] });
  await touch('touchStart', from);
  for (const to of path) {
    await touch('touchMove', to);
    if (rest) await page.waitForTimeout(rest);
  }
  await touch('touchEnd');
  await cdp.detach();
}

/** The page as it is when nobody can see it, and back. */
export const hide = (page: Page) => page.evaluate(() => {
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
  document.dispatchEvent(new Event('visibilitychange'));
});
