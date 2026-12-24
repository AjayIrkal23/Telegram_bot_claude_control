import { chromium } from '/home/mercy/.cache/bot-next/vpc/web/node_modules/@playwright/test/index.mjs';
const O = '/home/mercy/.cache/assist-work/design/';
const b = await chromium.launch({ channel: 'chrome' });
const p = await b.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
await p.goto('file:///home/mercy/.claude/runs/20261223-virtual-pc/design2/pages/w-home-phone.html');
const clip = { x: 0, y: 740, width: 390, height: 90 };
const v = { a: '', b: '.w .scroll{mask:none!important}', c: '.w .glass{backdrop-filter:blur(24px)!important}', d: '.w .scroll{mask:none!important}.w .glass{box-shadow:none!important}', e: '.amb::after{display:none!important}', f: '.w .glass{backdrop-filter:blur(8px)!important}' };
for (const [k, css] of Object.entries(v)) { const s = await p.addStyleTag({ content: css || '/**/' }); await p.waitForTimeout(100); await p.screenshot({ path: `${O}v-${k}.png`, clip }); await s.evaluate((e) => e.remove()); }
await b.close();
