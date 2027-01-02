// Scenario 24 (tests.md 2): on a touch window of 390×844 the edge of the mouse area is dragged up, down, closed and
// opened again, and turned sideways. Its place is kept for each PC and direction after a reload; the child of the screen
// gets no input from it, and one `rate` for each drag.
import type { Page } from '@playwright/test';
import { drawn, heard, swipe } from './pc/screen.ts';
import { expect, go, into, reload, test, type World } from './work/pc.ts';

test.use({ pcs: ['mercy', 'girni'] });

const INPUT = ['mv', 'btn', 'key', 'wheel', 'tap', 'text', 'paste'];
const RATE_AFTER_MS = 200;

const edge = (page: Page) => page.getByRole('separator', { name: 'Size of the mouse area' });
const value = async (page: Page) => Number(await edge(page).getAttribute('aria-valuenow'));

/** The middle of the handle, and the place where it would leave the mouse area this part of the room. */
async function places(page: Page, sideways: boolean) {
  const handle = (await edge(page).boundingBox())!;
  const room = (await edge(page).locator('xpath=..').boundingBox())!;
  const from = { x: handle.x + handle.width / 2, y: handle.y + handle.height / 2 };
  const to = (part: number) => (sideways
    ? { x: room.x + room.width * (1 - part), y: from.y }
    : { x: from.x, y: Math.min(room.y + room.height * (1 - part), room.y + room.height - 2) });
  return { from, to };
}

/**
 * One drag along these parts, resting at each, ends at the last one. No input reaches the PC, and it hears of the size
 * once: a rate at every rest would show as more than one.
 */
async function drag(world: World, page: Page, parts: number[], shows: number, sideways = false) {
  const { from, to } = await places(page, sideways);
  const told = heard(world);
  await swipe(page, [from, ...parts.map(to)], RATE_AFTER_MS + 150);
  await expect(edge(page)).toHaveAttribute('aria-valuenow', String(shows));
  await page.waitForTimeout(RATE_AFTER_MS + 500);
  expect(told('rate')).toHaveLength(1);
  expect(told(...INPUT)).toEqual([]);
}

/** A phone's window with the fine pixels of a phone: without them the picture never asks for more than the usual size. */
async function window_(page: Page, width: number, height: number) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 3, mobile: true });
}

test('the edge is dragged, closed and opened, kept for each PC and direction, and the PC hears one rate a drag', async ({ world }) => {
  const page = await into(world, 'mercy', 'phone');
  await page.getByRole('button', { name: 'Connect girni', exact: true }).click();
  await world.pairByCode(page, 'girni');
  await page.getByRole('button', { name: 'Unlock girni', exact: true }).click();
  await world.unlock(page);
  await window_(page, 390, 844);
  await go(page, 'mercy', 'screen');
  await drawn(page);
  await expect.poll(() => page.evaluate(() => devicePixelRatio)).toBe(3);
  await page.waitForTimeout(800);                    // the rate of the first picture is through
  const usual = await value(page);
  expect(usual).toBeGreaterThan(25);
  expect(usual).toBeLessThan(75);

  await drag(world, page, [0.25, 0.75, 0.25], 25);   // smaller, larger, smaller: the picture comes closer
  await drag(world, page, [0.75], 75);
  await drag(world, page, [0.4, 0.02], 0);           // below 15 %: closed
  await expect(edge(page)).toBeVisible();            // the handle stays at the edge
  await drag(world, page, [0.3, 0.75], 75);          // and opened again

  // Twice tapped: the default, right below the whole picture.
  const { from } = await places(page, false);
  await swipe(page, [from]);
  await swipe(page, [from]);
  await expect(edge(page)).toHaveAttribute('aria-valuenow', String(usual));
  await page.waitForTimeout(800);
  await drag(world, page, [0.25], 25);

  await window_(page, 844, 390);
  await expect(edge(page)).toHaveAttribute('aria-orientation', 'vertical');
  await expect(edge(page)).toHaveAttribute('aria-valuenow', '30');          // sideways has a place of its own
  await page.waitForTimeout(800);
  const side = await places(page, true);
  await swipe(page, [side.from, side.to(0.5)], RATE_AFTER_MS);
  await expect(edge(page)).toHaveAttribute('aria-valuenow', '50');

  await window_(page, 390, 844);
  await reload(page);
  await go(page, 'mercy', 'screen');
  await drawn(page);
  await expect(edge(page)).toHaveAttribute('aria-valuenow', '25');
  await window_(page, 844, 390);
  await expect(edge(page)).toHaveAttribute('aria-valuenow', '50');

  // The other PC, on the same device: its own places, so the defaults still.
  await window_(page, 390, 844);
  await go(page, 'girni', 'screen');
  await drawn(page, 'girni');
  await expect(edge(page)).toHaveAttribute('aria-valuenow', String(usual));
});
