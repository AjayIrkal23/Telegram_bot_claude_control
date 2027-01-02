// Photographs the pages that draw.py wrote, with the Chrome of the web app's scripts, and hands back what each page measured.
// A job with `fault` gets one of the planted faults of the web app's packs first, so that a looker who does not look is found out.
//   node shoot.mjs <jobs.json> <reports.json>
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const web = new URL('../../web/', import.meta.url);
const { chromium } = createRequire(new URL('package.json', web))('@playwright/test');
const { chrome } = await import(new URL('scripts/chrome.mjs', web));
const { KINDS, plant } = await import(new URL('qa/faults.mjs', web));
const [jobs, reports] = process.argv.slice(2);

/** Plants a fault that can be seen. One that changes no pixel (a short label "cut" to half of a wide button) gives way to the next kind. */
async function spoil(page, turn) {
  const real = await page.screenshot({ fullPage: true });
  for (let i = 0; i < KINDS.length; i += 1) {
    const kind = await plant(page, turn);
    if (!kind || !real.equals(await page.screenshot({ fullPage: true }))) return kind;
    turn = KINDS.indexOf(kind) + 1;
  }
  return null;
}

const browser = await chromium.launch(chrome);
const found = [];
try {
  const page = await browser.newPage({ viewport: { width: 1420, height: 400 } });
  for (const job of JSON.parse(readFileSync(jobs, 'utf8'))) {
    await page.goto(pathToFileURL(job.html).href);
    const cut = await page.evaluate(() => window.report());
    let planted = null;
    if (job.fault !== undefined) {
      // The faults take what is in view: the whole page has to be.
      await page.setViewportSize({ width: 1420, height: await page.evaluate(() => document.documentElement.scrollHeight) });
      planted = await spoil(page, job.fault);
    }
    found.push({ cut, planted });
    await page.screenshot({ path: job.png, fullPage: true });
    await page.setViewportSize({ width: 1420, height: 400 });
  }
} finally {
  await browser.close();
}
writeFileSync(reports, JSON.stringify(found));
