// Photographs the pages in the installed Chrome, one browser, no server:  node shots.mjs [part of a page's name] [size]
// Writes design/shots/<page>-<size>-<theme>.png and prints what the skill ui-floor-check measures.
import { existsSync, mkdirSync, readFileSync, readdirSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { chromium } from '/home/mercy/.cache/bot-next/vpc/web/node_modules/@playwright/test/index.mjs';

const design = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const [only = '', onlySize = ''] = process.argv.slice(2);
const SIZES = { phone: [390, 844], small: [360, 640], desk: [1440, 900] };
// Only for checking, when asked for by name: they go to the folder in SHOTS, not among the pictures of the design.
const CHECKS = { tablet: [768, 1024], laptop: [1280, 800] };
const PHONE_ONLY = /iphone|-phone/;
const script = join(homedir(), '.claude/skills/ui-floor-check/scripts/measure.js');
const measure = existsSync(script) ? readFileSync(script, 'utf8').trim().replace(/;$/, '') : null;
mkdirSync(join(design, 'shots'), { recursive: true });

const browser = await chromium.launch({ channel: 'chrome' });
try {
  for (const file of readdirSync(join(design, 'pages')).filter((name) => name.endsWith('.html') && name.includes(only))) {
    for (const [size, [width, height]] of Object.entries(CHECKS[onlySize] ? CHECKS : SIZES)) {
      if (!size.includes(onlySize) || (width > 600 && PHONE_ONLY.test(file))) continue;
      for (const theme of ['light', 'dark']) {
        const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2, colorScheme: theme, hasTouch: size !== 'desk' });
        const page = await context.newPage();
        const said = [];
        page.on('console', (line) => { if (line.type() === 'error') said.push(line.text()); });
        page.on('requestfailed', (request) => said.push(`missing ${request.url()}`));
        await page.goto(pathToFileURL(join(design, 'pages', file)).href);
        await page.evaluate(() => document.fonts.ready);
        await page.waitForTimeout(420);
        const name = `${file.replace('.html', '')}-${size}-${theme}`;
        await page.screenshot({ path: join(process.env.SHOTS ?? join(design, 'shots'), `${name}.png`), fullPage: file === 'parts.html' });
        if (measure) {
          const { width: _w, ...found } = await page.evaluate(`(${measure})()`);
          for (const [key, value] of Object.entries(found)) if (value?.length || (value && !Array.isArray(value))) said.push(`${key}: ${JSON.stringify(value).slice(0, 600)}`);
        }
        const high = await page.evaluate(() => [...document.querySelectorAll('.main, .scroll, .pc, .panel')].filter((e) => e.scrollHeight > e.clientHeight + 1).map((e) => `${e.className} ${e.scrollHeight}>${e.clientHeight}`));
        if (high.length) said.push(`taller than its box: ${high.join(', ')}`);
        console.log(said.length ? '!!' : 'ok', name, ...said.map((line) => `\n   ${line}`));
        await context.close();
      }
    }
  }
} finally {
  await browser.close();
}
