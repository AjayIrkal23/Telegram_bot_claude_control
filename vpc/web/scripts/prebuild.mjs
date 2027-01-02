// Runs before every build: Telegram's script has to be the one that was read (security.md 4, rule 5), and the PNG icons and launch
// pictures have to belong to icon.svg. They are drawn again, with the installed Chrome, only when the drawing or their lists changed.
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chrome } from './chrome.mjs';
import { launchPictures } from './launch.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const icons = resolve(here, '../public/icons');
const sha = (...parts) => parts.reduce((hash, part) => hash.update(part), createHash('sha256')).digest('hex');

const TELEGRAM = 'baa788a6f686f4238db1b82ce8e76470930af7411b18b521ebb95a2c1480a267';
const found = sha(readFileSync(resolve(here, '../public/vendor/telegram-web-app.js')));
if (found !== TELEGRAM) {
  console.error(`public/vendor/telegram-web-app.js is not the pinned file.\n  wanted ${TELEGRAM}\n  found  ${found}`);
  process.exit(1);
}

const drawing = readFileSync(resolve(icons, 'icon.svg'), 'utf8');
/** `inset`: how far the mark stays from the edge, for icons that a system cuts to a shape of its own. */
const ICONS = [
  { file: 'icon-192.png', size: 192 }, { file: 'icon-512.png', size: 512 },
  { file: 'maskable-512.png', size: 512, inset: 0.89 }, { file: 'apple-180.png', size: 180, inset: 0.89 },
  { file: 'badge-96.png', size: 96, badge: true },
  ...launchPictures(),
];
const stamp = resolve(here, 'icons.sha256');
const wanted = sha(drawing, ...['prebuild.mjs', 'launch.mjs'].map((name) => readFileSync(resolve(here, name))));
const drawn = existsSync(stamp) && readFileSync(stamp, 'utf8').trim() === wanted && ICONS.every(({ file }) => existsSync(resolve(icons, file)));

/** One colour on nothing, for the small sign of a notification: the mark with the larger hole. */
const BADGE = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96"><path fill="#fff" fill-rule="evenodd" '
  + 'd="M9 10H54a38 38 0 0 1 0 76H9a5 5 0 0 1-5-5V15a5 5 0 0 1 5-5zM54 27a21 21 0 1 0 0 42a21 21 0 0 0 0-42z"/></svg>';

function svgFor({ inset, badge }) {
  if (badge) return BADGE;
  if (!inset) return drawing;
  const shift = (512 * (1 - inset)) / 2;
  return drawing.replace(' rx="116"', '').replace('<g id="marks">', `<g id="marks" transform="translate(${shift} ${shift}) scale(${inset})">`);
}

if (!drawn) {
  const { chromium } = await import('@playwright/test');
  const browser = await chromium.launch(chrome);
  try {
    mkdirSync(resolve(icons, 'launch'), { recursive: true });
    for (const icon of ICONS) {
      const { size, width = size, height = size, ground, mark } = icon;
      const page = await browser.newPage({ viewport: { width, height } });
      // A launch picture: the icon as it is, in the middle of the page's own ground.
      await page.setContent(ground
        ? `<style>body{margin:0;display:grid;place-content:center;height:100vh;background:${ground}}svg{display:block;width:${mark}px;height:${mark}px}</style>${drawing}`
        : `<style>body{margin:0;background:none}svg{display:block;width:100vw;height:100vh}</style>${svgFor(icon)}`);
      await page.screenshot({ path: resolve(icons, icon.file), omitBackground: !ground });
      await page.close();
    }
  } finally {
    await browser.close();
  }
  writeFileSync(stamp, `${wanted}\n`);
  console.log(`drew ${ICONS.length} pictures`);
}
