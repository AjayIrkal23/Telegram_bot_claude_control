// Photographs pages in one headless Chrome, without a server:  node shots.mjs <part of the name>… [--measure] [--small] [--everything]
// It starts only while 4 GB are free in the group of all Claude commands, and ends the browser at once.
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium } from '/home/mercy/.cache/bot-next/vpc/web/node_modules/@playwright/test/index.mjs';
import { ROOT } from './kit.mjs';

const args = process.argv.slice(2);
const wanted = args.filter((a) => !a.startsWith('--'));
const measureIt = args.includes('--measure');
const OUT = process.env.SHOTS ?? join(ROOT, 'shots');
mkdirSync(OUT, { recursive: true });

const group = '/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/claude-code-bash';
const free = () => (Number(readFileSync(`${group}/memory.max`)) - Number(readFileSync(`${group}/memory.current`))) / 2 ** 30;
for (let i = 0; free() < 4; i += 1) {
  if (i >= 7000) { console.log(`only ${free().toFixed(1)} GB free, no browser started`); process.exit(3); }
  await new Promise((done) => setTimeout(done, 1000));
}

const script = join(homedir(), '.claude/skills/ui-floor-check/scripts/measure.js');
const floor = existsSync(script) ? readFileSync(script, 'utf8').trim().replace(/;$/, '') : null;
const files = readdirSync(join(ROOT, 'pages')).filter((f) => f.endsWith('.html') && (!wanted.length || wanted.some((w) => f.includes(w))))
  .sort((a, b) => Number(b.startsWith('desk-')) - Number(a.startsWith('desk-')));
// --everything: all pages, the phones once more at 360 x 640 (into $SHOTS_SMALL), and at the end the sheet, which shows the new pictures.
const every = args.includes('--everything');
const jobs = files.filter((f) => !every || f !== 'directions.html').map((file) => ({ file, small: args.includes('--small') }));
if (every) jobs.push(...files.filter((f) => f.endsWith('-phone.html')).map((file) => ({ file, small: true })), { file: 'directions.html', small: false });
const browser = await chromium.launch({ channel: 'chrome', args: ['--disable-extensions', '--enable-unsafe-swiftshader', '--use-angle=swiftshader']   /* else blurred bars let sharp text through near their edges */ });
try {
  for (const { file, small } of jobs) {
    const name = file.replace('.html', '');
    const desktop = name.startsWith('desk-');
    const [width, height] = desktop ? [1920, 1080] : name.endsWith('-desk') ? (small ? [768, 1024] : [1440, 900]) : name.endsWith('-phone') ? (small ? [360, 640] : [390, 844]) : [1080, 1600];
    const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: desktop ? 1 : name === 'directions' ? 1.5 : 2, colorScheme: 'dark' });
    const tab = await context.newPage();
    const said = [];
    tab.on('console', (line) => { if (line.type() === 'error') said.push(line.text()); });
    tab.on('requestfailed', (r) => said.push(`missing ${r.url()}`));
    await tab.goto(pathToFileURL(join(ROOT, 'pages', file)).href);
    await tab.evaluate(() => document.fonts.ready);
    await tab.waitForTimeout(150);
    const target = join(small && process.env.SHOTS_SMALL ? process.env.SHOTS_SMALL : OUT, `${name}${small ? '-small' : ''}.png`);
    await tab.screenshot({ path: target, fullPage: !/^d\d|^desk|^w-/.test(name) });
    if (desktop) execFileSync('magick', [target, '-quality', '88', join(ROOT, 'assets', `${name}.webp`)]);
    if (measureIt && !desktop) {
      if (floor) {
        const found = await tab.evaluate(`(${floor})()`);
        for (const [key, value] of Object.entries(found)) if (key !== 'width' && (value?.length || (value && !Array.isArray(value)))) said.push(`${key}: ${JSON.stringify(value).slice(0, 900)}`);
      }
      const texts = await tab.evaluate(() => {
        const out = [];
        const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        while (walk.nextNode()) {
          const text = walk.currentNode.textContent.trim();
          const el = walk.currentNode.parentElement;
          if (!text || !el || el.closest('.os-keys, .os-status, [data-pic]')) continue;
          const range = document.createRange();
          range.selectNodeContents(walk.currentNode);
          const style = getComputedStyle(el);
          for (const r of range.getClientRects()) {
            const x = r.x + r.width / 2;
            const y = r.y + r.height / 2;
            const top = document.elementFromPoint(x, y);
            if (r.width < 3 || !top || !(el === top || el.contains(top) || top.contains(el))) continue;
            let alpha = 1;
            for (let n = el; n; n = n.parentElement) alpha *= Number(getComputedStyle(n).opacity);
            out.push({ text: text.slice(0, 40), cls: el.className || el.tagName, color: style.color, size: parseFloat(style.fontSize), alpha, box: [r.x, r.y, r.width, r.height] });
          }
        }
        return out;
      });
      await tab.addStyleTag({ content: '*, *::before, *::after { color: transparent !important; } .ic, .chart { visibility: hidden !important; }' });
      const scratch = process.env.SCRATCH ?? '/tmp';
      await tab.screenshot({ path: join(scratch, `${name}${small ? '-small' : ''}-bg.png`) });
      writeFileSync(join(scratch, `${name}${small ? '-small' : ''}-texts.json`), JSON.stringify(texts));
    }
    console.log(said.length ? '!!' : 'ok', small ? `${name} 360` : name, ...said.map((line) => `\n   ${line}`));
    await context.close();
  }
} finally {
  await browser.close();
}
