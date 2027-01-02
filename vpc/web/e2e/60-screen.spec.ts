// Scenario 6 (tests.md 2): the fake picture is drawn; a click at a known point reaches the PC with its place from 0 to 1;
// a key arrives by its code; what is held is let go when the page loses him; and a desktop that was unlocked for the
// picture is locked again 60 s after the view was closed, and also after the page was only hidden. Both views: a computer
// with a mouse and a phone with touch.
import type { Page } from '@playwright/test';
import { nowhere, since } from './pc/logs.ts';
import { config, drawn, heard, hide, picture } from './pc/screen.ts';
import { confirm, expect, go, into, test, type World } from './work/pc.ts';

const SECRET = 'hunter2-screen';

/** A click or a tap at this part of the drawn picture: the PC gets the place first, then the button down and up. */
async function hits(world: World, page: Page, x: number, y: number, press: (atX: number, atY: number) => Promise<void>, b = 0) {
  const box = (await picture(page).boundingBox())!;
  const told = heard(world);
  await press(box.x + box.width * x, box.y + box.height * y);
  await expect.poll(() => told('btn')).toEqual([{ t: 'btn', b, down: true }, { t: 'btn', b, down: false }]);
  const before = told('mv', 'btn');
  const place = before.slice(0, before.findIndex(({ t }) => t === 'btn')).at(-1)!;
  expect(place.x).toBeCloseTo(x, 2);
  expect(place.y).toBeCloseTo(y, 2);
}

test('on a computer a click reaches the PC at its place, a key by its code, and nothing stays down', async ({ world }) => {
  const page = await into(world);
  const logs = since(world);
  await go(page, 'mercy', 'screen');
  await drawn(page);
  expect(config(world)).toMatchObject({ view_only: false, notice: false });

  // Until he says so, keys stay here and the picture is covered: that first click is not one for the PC.
  let told = heard(world);
  await page.getByRole('button', { name: 'Click to control mercy' }).click();
  await expect(page.getByText('Keyboard goes to mercy')).toBeVisible();
  expect(told('btn', 'key')).toEqual([]);

  await hits(world, page, 0.25, 0.75, (x, y) => page.mouse.click(x, y));
  await hits(world, page, 0.9, 0.1, (x, y) => page.mouse.click(x, y, { button: 'right' }), 2);

  told = heard(world);
  await page.keyboard.press('a');
  await expect.poll(() => told('key')).toEqual([{ t: 'key', code: 'KeyA', down: true }, { t: 'key', code: 'KeyA', down: false }]);

  told = heard(world);
  await page.getByRole('button', { name: 'Ctrl+Alt+Del', exact: true }).click();
  await expect.poll(() => told('tap')).toEqual([{ t: 'tap', code: 'Delete', mods: ['ControlLeft', 'AltLeft'] }]);

  // Held: the page says it is still there. Gone from him: everything is let go, and the word that it lives ends.
  told = heard(world);
  await page.keyboard.down('Shift');
  await expect.poll(() => told('ping').length, { timeout: 5000 }).toBeGreaterThanOrEqual(2);
  await page.evaluate(() => window.dispatchEvent(new Event('blur')));
  await expect.poll(() => told('release').length).toBe(1);
  await page.waitForTimeout(200);                    // a word that was on its way
  const after = heard(world);
  await page.waitForTimeout(1200);                   // two words would have come by now
  expect(after('ping')).toEqual([]);
  await page.keyboard.up('Shift');

  // What he types goes to the picture's child and to no log of the PC.
  await page.keyboard.type(SECRET);
  await expect.poll(() => told('key').length).toBeGreaterThan(SECRET.length);
  nowhere(world, SECRET);
  expect(logs.ran()).toEqual([]);
  expect(logs.did()).toEqual([]);
});

test('on a phone a tap clicks where the pointer is, in Touch where the finger is, and the keyboard writes', async ({ world }) => {
  const page = await into(world, 'mercy', 'phone');
  const logs = since(world);
  await go(page, 'mercy', 'screen');
  await drawn(page);

  // Trackpad (the default): the mouse area knows only ways, so a tap clicks in the middle, where the pointer starts.
  let told = heard(world);
  await page.getByRole('group', { name: 'Mouse area' }).tap();
  await expect.poll(() => told('btn')).toEqual([{ t: 'btn', b: 0, down: true }, { t: 'btn', b: 0, down: false }]);
  expect(told('mv').at(-1)).toMatchObject({ x: 0.5, y: 0.5 });

  told = heard(world);
  await page.getByRole('button', { name: 'Right mouse button' }).tap();
  await expect.poll(() => told('btn')).toEqual([{ t: 'btn', b: 2, down: true }, { t: 'btn', b: 2, down: false }]);

  await page.getByRole('button', { name: 'More', exact: true }).click();
  await page.getByRole('button', { name: /^Fingers/ }).click();
  await page.getByRole('dialog').getByRole('button', { name: /^Touch/ }).or(page.getByRole('dialog').getByRole('tab', { name: 'Touch' })).click();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await hits(world, page, 0.75, 0.25, (x, y) => page.touchscreen.tap(x, y));

  told = heard(world);
  await page.getByRole('button', { name: 'Keyboard', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Keyboard of mercy' })).toBeFocused();
  await page.keyboard.insertText('hi');
  await page.keyboard.press('Backspace');
  await expect.poll(() => told('text', 'tap')).toEqual([{ t: 'text', s: 'hi' }, { t: 'tap', code: 'Backspace' }]);

  expect(logs.ran()).toEqual([]);
  expect(logs.did()).toEqual([]);
});

test('a desktop unlocked for the picture is locked again 60 s after the view was closed, or the page hidden', async ({ world }) => {
  world.fixture('mercy', 'acts/power.unlock.json', { changed: true });
  const page = await into(world);
  const logs = since(world);
  const locks = () => logs.did().filter(({ act }) => act === 'power.lock').length;
  const unlockAndLook = async (nth: number) => {
    await go(page, 'mercy', 'settings', 'power');
    await page.getByRole('button', { name: 'Unlock desktop', exact: true }).click();
    await confirm(world, page, () => logs.did().filter(({ act }) => act === 'power.unlock').length === nth);
    await go(page, 'mercy', 'screen');
    await drawn(page);
  };
  /** Not before the minute is over, and then by itself. */
  const locksAfterAMinute = async (nth: number) => {
    await page.waitForTimeout(2500);                 // the agent looks once a second
    expect(locks()).toBe(nth - 1);
    world.clock(61);
    await expect.poll(locks).toBe(nth);
  };

  await unlockAndLook(1);
  world.clock(61);
  await page.waitForTimeout(2500);
  expect(locks()).toBe(0);                           // while he watches, nothing is locked

  await go(page, 'mercy', 'overview');
  await expect(picture(page)).toHaveCount(0);
  await locksAfterAMinute(1);

  await unlockAndLook(2);
  const told = heard(world);
  await hide(page);
  await expect.poll(() => told('pause').length).toBe(1);
  await locksAfterAMinute(2);

  expect(logs.did().map(({ act }) => act)).toEqual(['power.unlock', 'power.lock', 'power.unlock', 'power.lock']);
  expect(logs.ran()).toEqual([]);
});

test.describe('a shared PC', () => {
  test.use({ pcs: ['girni'] });

  test('the picture starts for looking only and with a notice at that PC', async ({ world }) => {
    const page = await into(world, 'girni');
    await go(page, 'girni', 'screen');
    await drawn(page, 'girni');
    expect(config(world, 'girni')).toMatchObject({ view_only: true, notice: true });
  });
});
