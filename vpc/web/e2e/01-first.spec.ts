// Scenario 1 (tests.md 2): a browser pairs with a code, the PIN is set already, it unlocks, and Home shows both PCs
// with their figures and the quick switches that each of them has.
import { expect, test } from './world.ts';

test('a browser pairs with a code, unlocks, and Home shows both PCs', async ({ world }) => {
  const page = await world.open('mercy', { size: 'desk' });
  await world.pairByCode(page, 'mercy');

  // The other PC, from its card on Home.
  await page.getByRole('button', { name: 'Connect girni', exact: true }).click();
  await world.pairByCode(page, 'girni');

  for (const pc of ['mercy', 'girni']) {
    await page.getByRole('button', { name: `Unlock ${pc}`, exact: true }).click();
    await world.unlock(page);
    await expect(page.getByRole('button', { name: `Unlock ${pc}`, exact: true })).toHaveCount(0);
  }

  // Home: the card of each PC with its way in and figures of the real PC.
  const screen = (pc: string) => page.getByRole('button', { name: `Screen of ${pc}`, exact: true });
  for (const pc of ['mercy', 'girni']) {
    await expect(screen(pc)).toBeVisible();
    await expect(page.locator(`[data-pc="${pc}"]`).filter({ has: screen(pc) }).getByText(/\d+ %/).first()).toBeVisible();
  }

  // The quick switches stand on the Overview of each PC (the drawn Home, design2, has none). What a PC lacks by the
  // caps of its fixtures is not offered for it.
  const switches = page.getByRole('group', { name: 'Quick switches' });
  for (const [pc, bluetooth] of [['mercy', 1], ['girni', 0]] as const) {
    // By the bar on top, not by the address: a page that is loaded anew is locked again.
    await page.getByRole('button', { name: pc, exact: true }).click();
    await expect(switches.getByRole('button', { name: 'Lock', exact: true })).toBeVisible();
    await expect(switches.getByRole('button', { name: 'Open Bluetooth', exact: true })).toHaveCount(bluetooth);
  }

  expect(world.sent().some(({ text }) => text?.includes('New device'))).toBe(true);
});
