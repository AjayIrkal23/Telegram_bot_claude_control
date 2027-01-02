// Steps that several scenarios of tests.md 2 begin with or repeat.
import type { Page } from '@playwright/test';
import { go } from '../work/pc.ts';
import { expect, type World } from '../world.ts';

/** The PIN on the pad of the sheet that is open, and its button, which says the deed ("Restart mercy"). */
export async function typePin(page: Page, pin: string) {
  const sheet = page.getByRole('dialog').filter({ has: page.getByRole('button', { name: '1', exact: true }) });
  for (const digit of pin) await sheet.getByRole('button', { name: digit, exact: true }).click();
  await sheet.locator('[data-kind="primary"]').click();
}

/**
 * After a press whose step asks first and asks for the PIN, once or twice (unlock, then the proof of this one step): until
 * `done` and no sheet is left but the `stay` sheets that were open before. What has to be held is held as a finger would;
 * the offer of a quicker way for the next time is declined.
 */
export async function proven(world: World, page: Page, done: () => Promise<boolean>, stay = 0) {
  const pad = page.getByRole('dialog').getByRole('button', { name: '1', exact: true });
  const later = page.getByRole('dialog').getByRole('button', { name: 'Not now', exact: true });
  const held = page.getByRole('dialog').getByRole('button', { name: /^Hold( to|:) / });
  await expect.poll(async () => {
    if (await later.isVisible()) await later.click();
    else if (await held.isVisible()) {
      await held.click({ delay: 1500 });                                   // the button wants 1.2 s
      await expect(held).toHaveCount(0);
    } else if (await pad.isVisible()) {
      await typePin(page, world.about.pin);
      await expect(pad).toHaveCount(0);
    }
    return await done() && await page.getByRole('dialog').count() === stay;
  }, { timeout: 20_000 }).toBe(true);
}

/** On a connected device: Paired devices, Connect a browser, the number that the other one shows, Allow. */
export async function allowByNumber(world: World, page: Page, pc: string, number: string, done: () => Promise<boolean> = () => inNow(page)) {
  await go(page, pc, 'settings', 'paired');
  const row = page.getByRole('button', { name: /^Connect a browser/ });
  await proven(world, page, () => row.isVisible());                       // a browser sees the list only unlocked
  await row.click();
  await page.getByLabel('The number that the browser shows').fill(number);
  await page.getByRole('button', { name: 'Allow', exact: true }).click();
  await proven(world, page, done);
}

/** Allowed: the page goes back to the list of the devices. */
export const inNow = (page: Page) => page.getByRole('button', { name: /^Connect a browser/ }).isVisible();

/** A browser of its own on `pc`, paired by the code of `vpc pair`, and the other PCs from their cards on Home. */
export async function paired(world: World, page: Page, pc: string, others: string[] = []) {
  await world.pairByCode(page, pc);
  for (const other of others) {
    await page.getByRole('button', { name: `Connect ${other}`, exact: true }).click();
    await world.pairByCode(page, other);
  }
  return page;
}
