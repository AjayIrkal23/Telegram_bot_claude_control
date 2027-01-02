// Scenario 3 (tests.md 2): a second browser asks to be let in by its number, the first one lets it in minutes later; a
// wrong number lets nobody in; its passkey opens both PCs; three wrong numbers close the asking, not the way in of
// those who are in; after Remove it is out.
import type { Page } from '@playwright/test';
import { allowByNumber, paired, proven } from './app/steps.ts';
import { yes } from './pc/ask.ts';
import { expect, test, type World } from './world.ts';
import { go } from './work/pc.ts';

const PCS = ['mercy', 'girni'];

/** The page of the second browser until it shows its number. */
async function ask(world: World, pc: string, page?: Page) {
  const there = await world.open(pc, { size: 'desk', in: page });
  await there.getByRole('button', { name: 'No code at hand? Connect by number', exact: true }).click();
  await there.getByRole('button', { name: 'Connect this browser', exact: true }).click();
  const shown = there.getByLabel(/^Number \d{4} \d{4}$/);
  await expect(shown).toBeVisible();
  return { there, number: (await shown.textContent())!.replace(/\D/g, '') };
}

/** The Check button of the last question in the chat. */
const check = (world: World) => world.sent().flatMap((message) => (message.reply_markup as { inline_keyboard?: { text: string; web_app?: { url: string } }[][] } | undefined)?.inline_keyboard ?? [])
  .flat().filter(({ text }) => text === 'Check').at(-1)?.web_app?.url;

const refused = (page: Page) => page.getByRole('alert').filter({ hasText: 'No browser shows this number.' }).isVisible();
const other = (number: string) => String((Number(number) + 1) % 1e8).padStart(8, '0');

test('a second browser is let in by its number, unlocks with a passkey, and is out once removed', async ({ world }) => {
  const first = await paired(world, await world.open('mercy'), 'mercy', ['girni']);
  const second = await world.open('mercy', { size: 'desk' });
  await world.passkey(second);

  for (const pc of PCS) {
    if (pc === 'girni') await second.getByRole('button', { name: 'Connect girni', exact: true }).click();
    if (pc === 'girni') {
      await second.getByRole('button', { name: 'No code at hand? Connect by number', exact: true }).click();
      await second.getByRole('button', { name: 'Connect this browser', exact: true }).click();
    } else {
      await ask(world, pc, second);
    }
    const shown = second.getByLabel(/^Number \d{4} \d{4}$/);
    await expect(shown).toBeVisible();
    const number = (await shown.textContent())!.replace(/\D/g, '');
    // The button of the chat leads to the page that the browser asked on, which for both PCs is mercy's.
    await expect.poll(() => check(world)).toBe(`https://${world.about.pcs.mercy.host}/tg/?pc=${pc}&view=approve`);
    if (pc === 'mercy') world.clock(180);

    await allowByNumber(world, first, pc, other(number), () => refused(first));
    await expect(shown).toBeVisible();
    await allowByNumber(world, first, pc, number);
    await expect(shown).toHaveCount(0);

    // Let in, and open for this once. The passkey for the next time asks for the PIN, which nobody has typed here: on mercy
    // when it is offered, on girni from "This app" after a "Not now". By the keyboard: each sheet comes up where the last
    // press was, and drops a click there as the second one of a double click.
    const press = (name: string) => second.getByRole('button', { name, exact: true }).press('Enter');
    await press('Go on');                                               // "Name this browser"
    if (pc === 'girni') {
      await press('Not now');
      await go(second, pc, 'settings', 'app');
      await second.getByRole('button', { name: /^Unlock with a passkey/ }).click();
    }
    await press('Make a passkey');
    await expect(second.getByText(`The PIN of ${pc}, once`)).toBeVisible();
    await second.keyboard.type(world.about.pin);
    await press('Confirm');
    await expect(second.getByText(`Next time your passkey unlocks ${pc}.`)).toBeVisible();
    await go(second);
  }

  for (const pc of PCS) {
    await go(second);
    await second.getByRole('button', { name: `More for ${pc}`, exact: true }).click();
    await second.getByRole('dialog').getByRole('button', { name: `Lock ${pc}`, exact: true }).click();
    await go(second, pc, 'overview');                                   // a locked page of a computer asks by itself
    const sheet = second.getByRole('dialog', { name: `Unlock ${pc}` });
    await sheet.getByRole('button', { name: 'Use passkey', exact: true }).click();
    await expect(sheet).toHaveCount(0);                                 // no PIN: the one of today let this browser in
    await expect(second.getByRole('button', { name: `Unlock ${pc}`, exact: true })).toHaveCount(0);
  }

  for (const pc of PCS) {
    await go(first, pc, 'settings', 'paired');
    await expect(first.getByRole('heading', { name: `2 devices control ${pc}` })).toBeVisible();
    await expect(first.getByRole('button', { name: /^More for / })).toHaveCount(2);
  }

  // Three wrong numbers in a row: a third browser may not ask, the second one still gets in.
  const third = await ask(world, 'mercy');
  for (let wrong = 1; wrong <= 3; wrong++) await allowByNumber(world, first, 'mercy', other(third.number), () => refused(first));
  await expect(third.there.getByLabel(/^Number /)).toHaveCount(0);
  await third.there.reload();
  await third.there.getByRole('button', { name: 'No code at hand? Connect by number', exact: true }).click();
  await third.there.getByRole('button', { name: 'Connect this browser', exact: true }).click();
  await expect(third.there.getByRole('alert').filter({ hasText: 'Too many tries.' })).toBeVisible();
  await second.reload();
  await go(second);
  await expect(second.getByRole('button', { name: 'More for mercy', exact: true })).toBeVisible();   // Home has it only for a PC that lets it in

  await go(first, 'mercy', 'settings', 'paired');
  const rows = first.getByRole('button', { name: /^More for / });
  await rows.nth(1).click();                                              // this one stands first
  await first.getByRole('dialog').getByRole('button', { name: 'Remove', exact: true }).click();
  await yes(first, /Remove Chrome on Linux from mercy/);
  await proven(world, first, async () => await rows.count() === 1);
  // Out: its card of mercy offers only to connect, and girni still lets it in.
  await expect(second.getByRole('button', { name: 'Connect mercy', exact: true })).toBeVisible();
  await expect(second.getByRole('button', { name: 'More for mercy', exact: true })).toHaveCount(0);
  await second.getByRole('button', { name: 'Connect mercy', exact: true }).click();
  await expect(second.getByRole('button', { name: 'No code at hand? Connect by number', exact: true })).toBeVisible();
});
