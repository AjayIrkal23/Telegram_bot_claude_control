import { stage } from '/home/mercy/.cache/bot-next/vpc/web/scripts/stage.mjs';
import { scenes } from '/home/mercy/.cache/bot-next/vpc/web/src/areas/claude/scenes.mjs';
const scene = scenes.find(({ name }) => name === 'claude-steps-wrong');
const now = await stage({ ...scene.set, dist: process.env.VPC_DIST, size: { width: 390, height: 844, touch: true, scale: 1 } });
try { await scene.do(now); console.log('went through'); } catch (error) { console.log(String(error).slice(0, 1500)); }
console.log(await now.page.evaluate(() => [...document.querySelectorAll('button')].filter((b) => /Log in/.test(b.textContent)).map((b) => `${b.textContent} disabled=${b.disabled} ${b.getBoundingClientRect().y}`)));
console.log(await now.page.evaluate(() => [...document.querySelectorAll('input')].map((b) => b.value)));
await now.page.screenshot({ path: `${process.env.TMPDIR}/why.png` });
await now.close();
