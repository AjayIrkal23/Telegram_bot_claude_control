// Scenario 21 (tests.md 2): every page of the registry and the pages inside a tab, of both PCs, in the real app, at every
// size of ui-shell.md 2.1, light and dark, with the checkers of scripts/fit.mjs. One test for each PC and theme, each below
// 15 minutes: run them one at a time with `-g "mercy, light"`.
import type { Page } from '@playwright/test';
import { COMPUTER, HAND } from '../scripts/atsizes.mjs';
import { contrast } from '../scripts/contrast.mjs';
import { focusField, misfits } from '../scripts/misfits.mjs';
import { readRegistry } from '../src/core/testing/registry.mjs';
import { inNow, paired, proven } from './app/steps.ts';
import { expect, go, test, type World } from './work/pc.ts';

test.use({ pcs: ['mercy', 'girni'] });

type Size = { width: number; height: number; font?: number; insets?: object; keyboard?: boolean; note?: string };
const TABS = ['overview', 'screen', 'terminal', 'files'];
const viewsOf = (pc: string) => [
  [],
  ...(readRegistry().pages as string[]).map((id) => (TABS.includes(id) ? [pc, id] : [pc, 'settings', id])),
  [pc, 'settings'], [pc, 'files', 'transfers'], [pc, 'files', 'share'], [pc, 'files', 'chat-files'], [pc, 'settings', 'paired', 'approve'], [pc, 'overview', 'talk'],
];

/** The app has drawn itself for the width that it has (core/state/size.ts). */
const banded = () => {
  const box = document.querySelector<HTMLElement>('#root [data-size]');
  return !box || box.dataset.size === (box.clientWidth >= 960 ? 'wide' : box.clientWidth >= 600 ? 'rail' : 'phone');
};

async function measure(page: Page, cdp: { send: (method: string, params: object) => Promise<unknown> }, size: Size) {
  const { width, height, font = 100, insets = {}, keyboard = false } = size;
  await cdp.send('Emulation.setSafeAreaInsetsOverride', { insets: { top: 0, bottom: 0, left: 0, right: 0, ...insets } });
  await page.evaluate((percent) => { document.documentElement.style.fontSize = percent === 100 ? '' : `${percent}%`; }, font);
  await page.setViewportSize({ width, height });
  const look = async () => {
    await page.waitForFunction(banded, undefined, { timeout: 5000 }).catch(() => {});
    await page.waitForTimeout(120);
    return page.evaluate(misfits, keyboard) as Promise<string[]>;
  };
  if (!keyboard) return look();
  const found = new Set<string>();
  for (const last of [false, true]) {                                         // the first and the last field
    if (!await page.evaluate(focusField, last)) break;
    await page.setViewportSize({ width, height: height - 300 });
    for (const what of await look()) found.add(what);
    await page.setViewportSize({ width, height });
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  }
  return [...found];
}

/** A browser of its own, paired with both PCs and unlocked on both. */
async function connected(world: World, size: 'phone' | 'desk', theme: 'light' | 'dark') {
  const page = await paired(world, await world.open('mercy', { size, theme }), 'mercy', ['girni']);
  for (const pc of ['mercy', 'girni']) {
    await go(page);
    await go(page, pc, 'settings', 'paired');
    const unlock = page.getByRole('button', { name: `Unlock ${pc}`, exact: true }).first();
    await proven(world, page, async () => {                                // the sheet may come by itself, or wants the tap
      if (await unlock.isVisible() && !await page.getByRole('dialog').count()) await unlock.click({ timeout: 1000 }).catch(() => {});
      return inNow(page);
    });
  }
  return page;
}

for (const pc of ['mercy', 'girni']) {
  for (const theme of ['light', 'dark'] as const) {
    test(`every page of ${pc} at every size: ${pc}, ${theme}`, async ({ world }) => {
      test.setTimeout(840_000);
      const wrong = new Map<string, string[]>();
      const add = (what: string, where: string) => wrong.set(what, [...(wrong.get(what) ?? []), where]);
      for (const [kind, sizes] of [['phone', HAND], ['desk', COMPUTER]] as const) {
        const page = await connected(world, kind, theme);
        const cdp = await page.context().newCDPSession(page);
        let view = '';
        page.on('pageerror', (error) => add(`${view} reports an error: ${error.message.slice(0, 160)}`, kind));
        for (const path of viewsOf(pc)) {
          view = path.join('/') || 'home';
          await measure(page, cdp, sizes[0]);
          await go(page);
          await go(page, ...path);
          await page.waitForTimeout(700);                                       // what the PC says has come
          for (const [at, size] of (sizes as Size[]).entries()) {
            const where = `${size.width}x${size.height}${size.note ? ` ${size.note}` : ''}`;
            const found = await measure(page, cdp, size);
            if (at === 0) found.push(...((await contrast(page)) as string[]).map((what) => `contrast: ${what}`));
            for (const what of found) add(`${view}: ${what}`, where);
          }
        }
        await page.context().close();
      }
      const lines = [...wrong].map(([what, where]) => `${what}  [${where.length}: ${where.slice(0, 3).join(', ')}]`);
      console.log(lines.join('\n'));
      expect(lines).toEqual([]);
    });
  }
}
