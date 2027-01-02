// The planted app of the tests of the tool, built and served to a browser; `run` presses it (press.test.mjs, controls.test.mjs).
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from '@playwright/test';
import { chrome } from '../../scripts/chrome.mjs';
import { scan } from '../list.mjs';
import { pressAll } from '../press.mjs';
import { build } from '../world.mjs';

export const PLANTED = fileURLToPath(new URL('./planted', import.meta.url));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css' };

/** A planted page whose elements carry the marks that the build of the check gives them: `mark(id, handlers, where)`. */
export const marked = (body, script) => `<!doctype html><body>${body}<script>
  const mark = (id, names, made) => {
    const el = document.getElementById(id);
    const props = Object.fromEntries(names.map((name) => [name, Object.assign(() => {}, { __qa: [made] })]));
    el.__reactProps$qa = props;
    window.__qa.made.set(props, made);
    return el;
  };
  ${script}
</script>`;

/** `open` of the planted app, with this page in it. */
export const showing = async (open, html) => { const shown = await open(); await shown.page.setContent(html); return shown; };

export async function withPlanted(use) {
  const work = mkdtempSync(join(tmpdir(), 'vpc-qa-planted-'));
  const dist = await build(join(work, 'dist'), PLANTED);
  const browser = await chromium.launch(chrome);
  const open = async () => {
    const context = await browser.newContext({ viewport: { width: 800, height: 600 } });
    await context.route('**/*', (route) => {
      const path = new URL(route.request().url()).pathname;
      const file = join(dist, path === '/' ? 'index.html' : path);
      try { return route.fulfill({ body: readFileSync(file), contentType: TYPES[extname(file)] ?? 'text/plain' }); } catch { return route.fulfill({ status: 404, body: '' }); }
    });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (error) => errors.push(String(error)));
    await page.goto('https://planted.test/');
    await page.waitForSelector('button');
    return { page, pcs: {}, errors, close: () => context.close() };
  };
  const { sites } = scan(PLANTED);
  const run = (more) => pressAll({ scenes: [{ name: 'one' }], open, sites, own: () => true, root: PLANTED, shot: join(work, 'shots'), sizes: ['desk'], ...more });
  try {
    await use({ work, sites, run, open });
  } finally {
    await browser.close();
    rmSync(work, { recursive: true, force: true });
  }
}
