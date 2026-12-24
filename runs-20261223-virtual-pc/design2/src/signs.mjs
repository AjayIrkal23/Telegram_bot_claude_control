// Turns ../signs/*.svg into PNG of 192 px in one headless Chrome:  node signs.mjs   (python3 signs.py draws the SVG)
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { chromium } from '/home/mercy/.cache/bot-next/vpc/web/node_modules/@playwright/test/index.mjs';
import { ROOT } from './kit.mjs';

const browser = await chromium.launch({ channel: 'chrome' });
const page = await browser.newPage({ viewport: { width: 192, height: 192 } });
for (const file of readdirSync(join(ROOT, 'signs')).filter((f) => f.endsWith('.svg'))) {
  await page.setContent(`<style>body{margin:0}svg{display:block;width:192px;height:192px}</style>${readFileSync(join(ROOT, 'signs', file), 'utf8')}`);
  await page.screenshot({ path: join(ROOT, 'signs', file.replace('.svg', '-192.png')) });
}
await browser.close();
