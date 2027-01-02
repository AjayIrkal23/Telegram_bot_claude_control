// Scenario 2 (tests.md 2): in Telegram a paired phone sees the figures without an unlock, the terminal asks for it, an
// init_data that only the bot's token has signed is refused, and after one PIN for each PC the fingerprint opens both
// again and again, each time with the token that the time before brought.
import { createHmac } from 'node:crypto';
import type { Page } from '@playwright/test';
import { test } from './world.ts';
import { expect, go, type World } from './work/pc.ts';

const TOKEN = '99:e2e-token';                             // the bot of the stack (vpc/tests/e2e/onepc.py)

/** What somebody who has the bot's token could make: the hash of Telegram's older check, and no signature of Telegram. */
function forged(signed: string): string {
  const fields = new URLSearchParams(signed);
  fields.delete('signature');
  fields.delete('hash');
  const text = [...fields].map(([key, value]) => `${key}=${value}`).sort().join('\n');
  const secret = createHmac('sha256', 'WebAppData').update(TOKEN).digest();
  fields.set('hash', createHmac('sha256', secret).update(text).digest('hex'));
  return fields.toString();
}

const stored = (page: Page) => page.evaluate(() => JSON.parse((window as unknown as { telegramBio: { token: string } }).telegramBio.token || '{}') as Record<string, string>);

/** The buttons of a PC's own page that open its unlock sheet: the header's comes first, the page may have its own. */
const unlockOf = (page: Page, pc: string) => page.getByRole('button', { name: `Unlock ${pc}`, exact: true });

/** From the list of the PC's settings, which asks for nothing by itself. */
async function tapUnlock(page: Page, pc: string) {
  await go(page, pc, 'settings');
  await unlockOf(page, pc).first().click();
}

/** `auth.lock`, from "More" of the PC's card on Home, done once the card offers no "Lock" any more. */
async function lock(page: Page, pc: string) {
  await go(page);
  const more = page.getByRole('dialog');
  const row = more.getByRole('button', { name: `Lock ${pc}`, exact: true });
  await page.getByRole('button', { name: `More for ${pc}`, exact: true }).click();
  await row.click();
  await page.getByRole('button', { name: `More for ${pc}`, exact: true }).click();
  await expect(more).toBeVisible();
  await expect(row).toHaveCount(0);
  await more.getByRole('button', { name: 'Close', exact: true }).click();
  await expect(more).toHaveCount(0);
}

/** A tap on "Unlock": the fingerprint answers by itself, no PIN is typed, and the PC hands over the next token. */
async function byFinger(page: Page, pc: string) {
  const before = (await stored(page))[pc];
  expect(before).toBeTruthy();
  await tapUnlock(page, pc);
  await expect.poll(async () => (await stored(page))[pc]).not.toBe(before);
  await expect(unlockOf(page, pc)).toHaveCount(0);
  await expect(page.getByRole('dialog', { name: `Unlock ${pc}` })).toHaveCount(0);
}

async function home(world: World) {
  const page = await world.openTelegram('mercy');
  await world.pairByCode(page, 'mercy');
  await page.getByRole('button', { name: 'Connect girni', exact: true }).click();
  await world.pairByCode(page, 'girni');
  return page;
}

test('in Telegram the figures show without an unlock, the terminal asks, and one fingerprint opens both PCs', async ({ world }) => {
  const page = await home(world);
  // The figures of both, without any unlock.
  await expect(page.getByRole('row', { name: /^CPU \d+ % \d+ %$/ })).toBeVisible();

  await page.getByRole('button', { name: 'Terminal', exact: true }).first().click();
  const sheet = page.getByRole('dialog', { name: 'Unlock mercy' });
  await expect(sheet.getByRole('button', { name: 'Unlock mercy', exact: true })).toBeVisible();
  expect(await stored(page)).toEqual({});
  await sheet.getByRole('button', { name: 'Close', exact: true }).click();
  await expect(sheet).toHaveCount(0);

  for (const pc of ['mercy', 'girni']) {
    await tapUnlock(page, pc);
    await world.unlock(page, world.about.pin, true);
    await page.getByRole('button', { name: 'Switch on', exact: true }).click();
    await expect(page.getByText(`Next time your fingerprint unlocks ${pc}.`)).toBeVisible();
  }
  expect(Object.keys(await stored(page)).sort()).toEqual(['girni', 'mercy']);

  for (const pc of ['mercy', 'girni']) {
    for (let time = 0; time < 2; time++) {                      // the second time only the token of the first one opens it
      await lock(page, pc);
      await byFinger(page, pc);
    }
  }
});

test('an init_data that is only signed with the token of the bot lets nobody in', async ({ world }) => {
  const page = await home(world);
  await expect(page.getByText(/\d+ %/).first()).toBeVisible();
  const signed = await world.tell<string>({ do: 'init_data' });
  const launch = new URLSearchParams({ tgWebAppData: forged(signed), tgWebAppVersion: '9.6', tgWebAppPlatform: 'android', tgWebAppThemeParams: '{}' });
  await page.goto('about:blank');                               // else only the address changes and nothing starts anew
  await page.goto(world.url('mercy', `/tg/#${launch}`));
  await expect(page.getByRole('alert').filter({ hasText: 'Telegram\'s sign-in is too old.' })).toBeVisible();
  await expect(page.getByText(/\d+ %/)).toHaveCount(0);
});
