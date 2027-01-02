// Scenario 28 (tests.md 2): only one PC. Home, search, settings and Your PCs speak of one PC; the web login of a shared PC
// says what it risks and ends where a PC of his alone joins; without a desktop every page opens or says what is missing.
import type { Page } from '@playwright/test';
import { CAPS } from '../src/core/testing/fixtures.ts';
import { readRegistry } from '../src/core/testing/registry.mjs';
import { proven } from './app/steps.ts';
import { phoneWithBoth, setLogin, signIn } from './login/steps.ts';
import { byCode, invite, join, yourPcs } from './pcs/steps.ts';
import { expect, go, into, test } from './work/pc.ts';

const SHARED = 'Other people use this PC with your login and could read this password. Take one that you use nowhere else.';
/** What must not stand on a page with one PC: "both", or the name of a PC that is not there, or what it says of itself. */
const OTHERS = { mercy: /\b[Bb]oth\b|girni|\blab\b|Office server/, girni: /\b[Bb]oth\b|mercy|\blab\b|Home desktop/ };

for (const pc of ['mercy', 'girni'] as const) {
  test.describe(`only ${pc}`, () => {
    test.use({ pcs: [pc] });

    test(`Home, search, settings and Your PCs speak of ${pc} alone`, async ({ world }) => {
      const page = await into(world, pc);
      const clean = async (area: ReturnType<Page['locator']>) => expect(await area.innerText()).not.toMatch(OTHERS[pc]);
      await go(page);
      await expect(page.getByRole('button', { name: 'Add another PC', exact: true })).toBeVisible();
      await clean(page.locator('body'));
      await page.keyboard.press('Control+k');
      const search = page.getByRole('dialog', { name: 'Search' });
      await expect(search.getByPlaceholder(`Search ${pc}`)).toBeVisible();
      await clean(search);
      await search.getByPlaceholder(`Search ${pc}`).fill('a');
      await expect(search.getByRole('region').first()).toBeVisible();
      await clean(search);
      await search.getByRole('button', { name: 'Close', exact: true }).click();
      await expect(search).toHaveCount(0);                  // closing it is a step back in the history
      await go(page, pc, 'settings');
      await expect(page.getByRole('main')).toContainText('Wi-Fi');
      await clean(page.locator('body'));
      await yourPcs(page, pc);
      await expect(page.getByRole('button', { name: 'Add a PC', exact: true })).toBeVisible();
      await clean(page.locator('body'));
    });
  });
}

test.describe('a shared PC that stands alone', () => {
  test.use({ pcs: ['girni'], joined: true, spare: ['mercy'] });

  test('its web login says what it risks, and ends as soon as a PC of his alone is in the list', async ({ world }) => {
    const phone = await world.openTelegram('girni');
    await world.pairByCode(phone, 'girni');
    await go(phone, 'girni', 'settings', 'app');
    const set = phone.getByRole('button', { name: 'Set name and password', exact: true });
    await proven(world, phone, () => set.isVisible());
    await set.click();
    const sheet = phone.getByRole('dialog', { name: 'Name and password' });
    await expect(sheet.getByText(SHARED)).toBeVisible();
    await sheet.getByRole('button', { name: 'Close', exact: true }).click();
    await setLogin(world, phone, undefined, 'girni');
    const before = await world.open('girni', { size: 'desk' });
    await expect(before.getByText(SHARED)).toBeVisible();
    await signIn(before);
    await expect(before.getByLabel('Password')).toHaveCount(0);

    const page = await byCode(world, 'girni');
    await page.getByRole('button', { name: 'Unlock girni', exact: true }).first().click();
    await world.unlock(page);
    await join(world, await invite(world, page, { at: 'girni' }), 'mercy');
    const after = await world.open('girni', { size: 'desk' });
    await expect(after.getByText(/^Others use this PC too, so your password is not asked here\./)).toBeVisible();
    await expect(after.getByLabel('Password')).toHaveCount(0);

    // What girni's section says on the page of the PC of his alone, which lists both, and on girni's own page.
    const elsewhere = /^mercy is yours alone\. Set the web login there; the one on this PC ends\./;
    const mine = await phoneWithBoth(world);                                // the web login is set in Telegram alone
    await go(mine, 'girni', 'settings', 'app');
    const unlock = mine.getByRole('button', { name: 'Unlock girni', exact: true }).first();
    await proven(world, mine, async () => {
      if (await unlock.isVisible() && !await mine.getByRole('dialog').count()) await unlock.click({ timeout: 1000 }).catch(() => {});
      return mine.getByText(elsewhere).isVisible();
    });
    await go(phone, 'girni', 'overview');
    await go(phone, 'girni', 'settings', 'app');
    await proven(world, phone, () => phone.getByText(elsewhere).isVisible());
  });
});

test.describe('a shared PC without a desktop', () => {
  test.use({ pcs: ['girni'] });

  test('every page opens or says what is missing, and nothing offers what it lacks', async ({ world }) => {
    world.fixture('girni', 'caps.json', { ...CAPS.girni, desktop: false, gnome: false, printing: false, x11: false, extension: false });
    await world.off('girni');
    await world.on('girni');
    const page = await into(world, 'girni');
    const { pages, desktop } = readRegistry() as { pages: string[]; desktop: string[] };
    const main = page.getByRole('main');
    const faults: string[] = [];
    for (const id of pages) {
      await go(page, ...(['overview', 'screen', 'terminal', 'files'].includes(id) ? ['girni', id] : ['girni', 'settings', id]));
      const says = desktop.includes(id) ? 'girni has no desktop.' : id === 'printers' ? 'girni has no print service.' : '';
      if (says) await expect(main).toContainText(says);
      await page.waitForTimeout(700);                       // the page asks the PC
      const text = await main.innerText();
      if (!text.trim() || /stopped because of a fault|could not be loaded|could not read|has not answered|does not know that|no such page|undefined|\[object |\bNaN\b/.test(text)) {
        faults.push(`${id}: ${text.slice(0, 120)}`);
      }
    }
    expect(faults).toEqual([]);

    await go(page);
    await expect(page.getByRole('button', { name: 'Screen of girni', exact: true })).toHaveCount(0);
    await expect(page.getByRole('button', { name: 'Screen', exact: true })).toHaveCount(0);
    await page.keyboard.press('Control+k');
    const search = page.getByRole('dialog', { name: 'Search' });
    for (const word of ['Displays', 'Screen']) {
      await search.getByPlaceholder('Search girni').fill(word);
      await page.waitForTimeout(500);
      for (const hit of await search.getByRole('button', { name: new RegExp(`^${word}\\b`) }).all()) await expect(hit).toHaveAttribute('aria-disabled', 'true');
    }
  });
});
