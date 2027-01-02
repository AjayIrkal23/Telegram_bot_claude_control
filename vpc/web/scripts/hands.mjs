// What the steps of a scene do with the page, so that each of them does it the same way.

export const button = (page, name) => page.getByRole('button', { name, exact: true });
/** The button that is held: "Hold to restart girni". */
export const held = (page) => page.getByRole('button', { name: /^Hold/ });
/** The button of an open unlock sheet, "Unlock girni": the header of the page has one with the same words. */
export const unlocks = (page) => page.locator('dialog[open]').getByRole('button', { name: /^Unlock / });
/** The button below the keys of the PIN. It says the deed for which the PIN is asked: "Restart girni". */
export const proves = (page) => page.locator('dialog[open]').filter({ has: button(page, '1') }).locator('[data-kind="primary"]');
/** Answers an open question ("Turn off Wi-Fi on mercy") and waits until its sheet has gone. */
export const sayYes = async (page) => {
  await page.locator('dialog[open] [data-answer]').click();
  await page.waitForTimeout(350);
};
/** Holds the button for as long as it wants to be held. */
export async function hold(page) {
  const box = await held(page).boundingBox();
  await page.mouse.move(box.x + 40, box.y + 20);
  await page.mouse.down();
  await page.waitForTimeout(1350);
  await page.mouse.up();
}
/** Types the PIN of the fake PCs on the keypad. */
export async function typePin(page, pin = '246813') {
  for (const digit of pin) await button(page, digit).click();
}
