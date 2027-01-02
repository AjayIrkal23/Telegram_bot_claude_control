// What scenarios 27 to 29 (tests.md 2) share: Your PCs, an invitation, a third PC that joins with it, what a page is
// told about the PCs, and what the browser keeps.
import type { Page } from '@playwright/test';
import { proven } from '../app/steps.ts';
import { go } from '../work/pc.ts';
import { expect, type World } from '../world.ts';

export const yourPcs = (page: Page, pc = 'mercy') => go(page, pc, 'settings', 'pcs');

/** A browser of its own on a computer that connects by code, also where the page asks to sign in first. */
export async function byCode(world: World, pc = 'mercy') {
  const page = await world.open(pc, { size: 'desk' });
  const other = page.getByRole('button', { name: 'Another way in', exact: true });
  await expect(other.or(page.getByLabel('Pairing code')).first()).toBeVisible();
  if (await other.isVisible()) await other.click();
  await world.pairByCode(page, pc);
  return page;
}

/** Your PCs, Add a PC: an invitation, read as he would read it. */
export async function invite(world: World, page: Page, { login = false, at = 'mercy' } = {}) {
  await go(page, at, 'settings', 'pcs', 'add');
  const none = page.getByRole('tab', { name: 'No', exact: true });
  await proven(world, page, () => none.isVisible());                      // a phone or a browser may have to unlock first
  await none.click();
  if (login) await page.getByRole('switch', { name: 'Show it after my web login' }).click();
  await page.getByRole('button', { name: 'Make an invitation', exact: true }).click();
  const show = page.getByRole('button', { name: 'Show', exact: true });
  await proven(world, page, () => show.isVisible());
  await show.click();
  return (await page.getByText(/^vpc1\./).textContent())!;
}

/** The third PC is switched on and takes the invitation, as its setup would with `admin join`. */
export async function join(world: World, line: string, pc = 'lab') {
  await world.tell({ do: 'add', name: pc });
  await world.admin(pc, 'join', { line, others_use_it: false });
}

/** From the card of each on Home: this browser is connected to them too. */
export async function connect(world: World, page: Page, others: string[]) {
  await go(page);
  for (const other of others) {
    await page.getByRole('button', { name: `Connect ${other}`, exact: true }).click();
    await world.pairByCode(page, other);
  }
}

/** The names in the page file and in the shortcuts of the manifest that the page's own address gives. */
export const listed = (page: Page) => page.evaluate(async () => {
  const read = async (path: string) => (await fetch(path, { cache: 'no-store' })).json();
  const [config, manifest] = [await read('/config.json') as { pcs: { name: string }[] }, await read('/manifest.webmanifest') as { shortcuts: { url: string }[] }];
  const named = manifest.shortcuts.map(({ url }) => new URL(url, location.origin).searchParams.get('pc')!);
  return { config: config.pcs.map(({ name }) => name).sort(), manifest: [...new Set(named)].sort() };
});

/** Every key this browser keeps for the page's address: its storage and the entries of its databases. */
export const kept = (page: Page) => page.evaluate(async () => {
  const got = <T,>(ask: IDBRequest<T>) => new Promise<T>((done, failed) => { ask.onsuccess = () => done(ask.result); ask.onerror = () => failed(ask.error); });
  const all = [...Object.entries(localStorage).map(([key, value]) => `${key}=${value}`), ...Object.keys(sessionStorage)];
  for (const { name } of await indexedDB.databases()) {
    const base = await got(indexedDB.open(name!));
    for (const store of base.objectStoreNames) all.push(...(await got(base.transaction(store).objectStore(store).getAllKeys())).map((key) => `${name}/${store}/${String(key)}`));
    base.close();
  }
  return all.sort();
});

/** The times a page was loaded from now on. */
export function loads(page: Page) {
  const seen = { count: 0 };
  page.on('load', () => { seen.count += 1; });
  return seen;
}

/** Take off the list, in the sheet of that PC on Your PCs; what the page says after it is returned. */
export async function takeOff(world: World, page: Page, name: string, at = 'mercy') {
  await yourPcs(page, at);
  const row = page.getByRole('button', { name: new RegExp(`^${name} `) });        // its mark in the navigation is the name alone
  await proven(world, page, () => row.isVisible());
  await row.click();
  await page.getByRole('dialog', { name, exact: true }).getByRole('button', { name: 'Take off the list', exact: true }).click();
  const told = page.getByRole('dialog', { name: `${name} is off the list` });
  let words = '';
  await proven(world, page, async () => {
    if (await told.isVisible()) {
      words = await told.innerText();
      await told.getByRole('button', { name: 'Done', exact: true }).click();
      await expect(told).toHaveCount(0);
    }
    return words !== '';
  });
  return words;
}
