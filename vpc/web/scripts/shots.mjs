// The pictures that Chrome shows before it installs the app, and the mark of each PC for its shortcut (contracts 20.1). They are public:
// the PCs behind them are fakes, with made-up figures, folders and output.   node scripts/shots.mjs [<area>,<area>|all|none]
// Run it again when the look of the app has changed; `all` (the default) needs areas that build.
import { chromium } from '@playwright/test';
import { existsSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { web, withBuild } from './built.mjs';
import { pcs, SHOTS } from './manifests.mjs';
import { stage } from './stage.mjs';
import { chrome } from './chrome.mjs';

const wanted = (process.argv[2] ?? 'all').split(',').filter((area) => area !== 'none');
const has = (area) => (wanted.includes('all') || wanted.includes(area)) && existsSync(join(web, `src/areas/${area}/index.tsx`));
const icons = join(web, 'public/icons');
const phone = { width: 390, height: 844, touch: true, scale: 2 };
const now = () => Math.round(Date.now() / 1000);

/** Both PCs know this phone on both pages, so no card asks for anything. */
const devices = {
  browser_door: true,
  rows: pcs.map(({ host }, i) => ({ id: `d${i}`, label: 'Phone', door: 'web', phone: true, origin: `https://${host}`, browser: 'Chrome on Android', last_used: now(), this: i === 0 })),
};
const quiet = Object.fromEntries(pcs.map(({ name }) => [name, { topics: { devices } }]));

const ESC = '\x1b[';
const OUTPUT = [
  `${ESC}1;32mpc${ESC}0m:${ESC}1;34m~/garden${ESC}0m$ npm test`, '', ` ${ESC}32m✓${ESC}0m water.test.js ${ESC}2m(12 tests)${ESC}0m`, ` ${ESC}32m✓${ESC}0m light.test.js ${ESC}2m(9 tests)${ESC}0m`,
  ` ${ESC}32m✓${ESC}0m weather.test.js ${ESC}2m(21 tests)${ESC}0m`, '', `${ESC}42;30m PASS ${ESC}0m 42 tests in 3.1 s`, '', `${ESC}1;32mpc${ESC}0m:${ESC}1;34m~/garden${ESC}0m$ git status --short`,
  ` ${ESC}31mM${ESC}0m water.js`, ` ${ESC}31mM${ESC}0m water.test.js`, `${ESC}1;32mpc${ESC}0m:${ESC}1;34m~/garden${ESC}0m$ `,
].join('\r\n');
const row = { id: 't00000001', title: 'garden', root: false, folder: '/home/me/garden', command: 'bash', created: now() - 720, dead: false, status: null, viewers: 0 };

const PICTURES = {
  'phone-home': { set: { size: phone, pcs: quiet } },
  'wide-home': { set: { size: { width: 1440, height: 900, scale: 1 }, pcs: quiet } },
  'phone-terminal': {
    area: 'terminal',
    set: { size: phone, path: [pcs[0].name, 'terminal'], pcs: { ...quiet, [pcs[0].name]: { topics: { devices, terms: { rows: [row] } }, acts: { 'term.attach': { ticket: 'T' } } } } },
    do: async ({ page }) => {
      await page.routeWebSocket(/\/ws\/term$/, (socket) => socket.onMessage((message) => {
        if (typeof message !== 'string' || !JSON.parse(message).ticket) return;
        socket.send(JSON.stringify({ t: 'ok', id: row.id, title: row.title, root: false }));
        socket.send(Buffer.from(OUTPUT));
      }));
      await page.getByText(row.title, { exact: true }).first().click();
      await page.waitForTimeout(1500);
    },
  },
};

async function marks() {
  const lacks = pcs.filter(({ name }) => !existsSync(join(icons, `${name}-192.png`)));
  if (!lacks.length) return;
  const browser = await chromium.launch(chrome);
  try {
    for (const { name, letter, shape } of lacks) {
      const page = await browser.newPage({ viewport: { width: 192, height: 192 } });
      const sign = shape === 'circle' ? 'border-radius:50%;background:#ebecee;color:#17181a' : 'border-radius:26px;box-shadow:inset 0 0 0 8px #ebecee;color:#ebecee';
      await page.setContent(`<style>body{margin:0;background:#17181a}div{display:grid;place-content:center;width:118px;height:118px;margin:37px;font:700 56px sans-serif;${sign}}</style><div></div>`);
      await page.evaluate((text) => { document.querySelector('div').textContent = text; }, letter);
      await page.screenshot({ path: join(icons, `${name}-192.png`) });
      console.log(`drew the mark of ${name}`);
    }
  } finally {
    await browser.close();
  }
}

await marks();
mkdirSync(join(icons, 'shots'), { recursive: true });
await withBuild(wanted, async (dist) => {
  for (const { name } of SHOTS) {
    const { area, set, do: act } = PICTURES[name];
    if (area && !has(area)) { console.log(`left out ${name}: the area ${area} is not in this build`); continue; }
    const view = await stage({ dist, ...set });
    try {
      await act?.(view);
      await view.page.waitForTimeout(600);
      await view.page.screenshot({ path: join(icons, `shots/${name}.png`) });
      console.log(`took ${name}`);
    } finally {
      await view.close();
    }
  }
});
