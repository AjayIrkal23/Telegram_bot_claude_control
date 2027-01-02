// The web login of the scenarios 25 and 26 (tests.md 2): set by his phone in the app inside Telegram, as he sets it, and
// a browser that signs in with it.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { Page } from '@playwright/test';
import { proven } from '../app/steps.ts';
import { go } from '../work/pc.ts';
import { expect, type World } from '../world.ts';

export const USER = 'blue.heron-73';
export const PASSWORD = 'nine kettles hum at dawn 42';

/** His phone in Telegram, connected to both PCs. */
export async function phoneWithBoth(world: World) {
  const phone = await world.openTelegram('mercy');
  await world.pairByCode(phone, 'mercy');
  await phone.getByRole('button', { name: 'Connect girni', exact: true }).click();
  await world.pairByCode(phone, 'girni');
  return phone;
}

/** What vpc-root of mercy keeps of the login, or that of the PC that holds it. */
export function kept(world: World, pc = 'mercy'): { hash?: string; salt?: string; round?: number; hold?: number | null } {
  return JSON.parse(readFileSync(join(world.about.pcs[pc].dir, 'root/login.json'), 'utf8'));
}

/** "This app", Web login: a name and a password. */
export async function setLogin(world: World, phone: Page, password = PASSWORD, pc = 'mercy') {
  await go(phone, pc, 'settings', 'app');
  const set = phone.getByRole('button', { name: /^(Set name and password|New password)$/ });
  const locked = phone.getByRole('button', { name: /^Web login/ });
  await proven(world, phone, async () => {              // the page asks by itself, or after a tap on its row
    if (await locked.isVisible() && !await phone.getByRole('dialog').count()) await locked.click({ timeout: 1000 }).catch(() => {});
    return set.isVisible();
  });
  const before = await set.textContent() === 'New password' ? kept(world, pc).hash : undefined;
  await set.click();
  const sheet = phone.getByRole('dialog', { name: 'Name and password' });
  await sheet.getByLabel('Name', { exact: true }).fill(USER);
  await sheet.getByLabel('New password').fill(password);
  await sheet.getByLabel('The same again').fill(password);
  await sheet.getByRole('button', { name: 'Set', exact: true }).click();
  await proven(world, phone, async () => {
    try { return Boolean(kept(world, pc).hash) && kept(world, pc).hash !== before; } catch { return false; }
  });
  await expect(phone.getByText(`Name ${USER}`)).toBeVisible();
}

/**
 * girni takes the passes of mercy and mercy gives them (contracts 25.3), sent by a phone of the test's own. The page's
 * "Show girni too?" does the same and 25-login presses it in a test of its own: what is proven after this helper does not
 * hang on that button.
 */
export const trustGirni = (world: World) => world.tell({ do: 'trust' });

/** The form of the page before the login. */
export async function signIn(page: Page, { user = USER, password = PASSWORD, stay = true } = {}) {
  await page.getByLabel('Name', { exact: true }).fill(user);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('checkbox', { name: 'Stay signed in on this device' }).setChecked(stay);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
}

export const form = (page: Page) => page.getByRole('heading', { name: 'Sign in' });
