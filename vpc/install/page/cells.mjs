// One picture of each state for the sheets that somebody looks at (vpc/web/qa/LOOK.md), cut to the page itself and by turns at
// each size and theme; two copies hold a planted fault, so that a looker who does not look is found out. Not shipped.
import { randomInt } from 'node:crypto';
import { writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';

import { plant } from '../../web/qa/faults.mjs';

const TURNS = [[360, 'light'], [768, 'dark'], [1440, 'light'], [360, 'dark'], [768, 'light'], [1440, 'dark']];

/** `count`: how many states there are; where the two faults stand nobody knows before he has looked. */
export function cells(out, count) {
  const rows = new Map(), half = Math.floor(count / 2);
  const planted = new Set([randomInt(half), half + randomInt(half)]);
  async function keep(page, state, name, turn, more) {
    const [width, theme] = TURNS[turn % TURNS.length];
    const box = await page.evaluate(() => {
      const main = document.querySelector('main').getBoundingClientRect();
      return { x: Math.max(0, main.left - 24), width: Math.min(innerWidth, main.width + 48), height: Math.max(200, main.bottom + scrollY) };
    });
    const file = `${name}.png`;
    await page.screenshot({ path: join(out, file), fullPage: true, clip: { y: 0, ...box } });
    rows.set(file, { file: join('pictures', file), place: `${await page.locator('main').getAttribute('data-page')}: ${state.id}`,
      text: await page.evaluate(() => document.body.innerText), what: `${state.id}  ${width} ${theme}`, ...more });
  }
  return {
    async take(page, state, turn) {
      const [width, theme] = TURNS[turn % TURNS.length];
      await page.emulateMedia({ colorScheme: theme });
      await page.setViewportSize({ width, height: 1000 });
      await page.evaluate(() => document.querySelectorAll('.stays').forEach((one) => { one.style.position = 'static'; }));
      await keep(page, state, `cell-${state.id}`, turn, {});
      if (!planted.has(turn)) return;
      const kind = await plant(page, randomInt(4));
      if (kind) await keep(page, state, `cell-other-${turn < half ? 0 : 1}`, turn, { covers: [], planted: kind });
    },
    write: () => writeFileSync(join(dirname(out), 'pictures.json'), JSON.stringify([...rows.values()].sort((a, b) => (a.what < b.what ? -1 : 1)), null, 1)),
  };
}
