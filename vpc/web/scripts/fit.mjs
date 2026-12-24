// The phone layout, measured (ui-shell.md 2.1).   node scripts/fit.mjs [<area>…|all]
// Builds the named areas once, opens every scene of src/areas/<area>/scenes.mjs (without an area those of the core) at all sizes of the
// table there and ends with an error that names scene, size and element. Scenes are those of look.mjs; `set.size` keeps a scene on the
// phone ('phone') or on a computer (any other). No server; everything ends with the command.
//   VPC_ONLY=<part of a name>   only these scenes            VPC_SHOTS=<folder>   a picture of each scene at each size
//   VPC_AT_ONCE=1               one window at a time, where memory is short (0.5 GB)
import { existsSync, mkdirSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { inWindows, web, withBuild } from './built.mjs';
import { focusField, misfits } from './misfits.mjs';
import { stage } from './stage.mjs';

const KEYBOARD = 300;
const HAND = [
  { width: 390, height: 844 }, { width: 360, height: 640 }, { width: 430, height: 932 }, { width: 640, height: 360 }, { width: 844, height: 390 },
  { width: 820, height: 1180 }, { width: 1180, height: 820 },
  { width: 390, height: 844, insets: { top: 47, bottom: 34 }, note: 'notch' }, { width: 844, height: 390, insets: { left: 47, right: 47 }, note: 'notch' },
  { width: 360, height: 640, font: 130, note: 'font 130 %' }, { width: 390, height: 844, font: 130, note: 'font 130 %' },
  { width: 360, height: 640, keyboard: true, note: 'keyboard' }, { width: 390, height: 844, keyboard: true, note: 'keyboard' },
];
const COMPUTER = [{ width: 1440, height: 900 }, { width: 1280, height: 800 }];

const areas = process.argv.slice(2);
const known = existsSync(join(web, 'src/areas')) ? readdirSync(join(web, 'src/areas')).filter((name) => existsSync(join(web, 'src/areas', name, 'index.tsx'))) : [];
const files = [
  ...(!areas.length || areas.includes('all') ? [{ area: 'core', path: join(web, 'scripts/scenes.mjs') }] : []),
  ...(areas.includes('all') ? known : areas).map((area) => ({ area, path: join(web, 'src/areas', area, 'scenes.mjs') })),
];
const missing = files.filter(({ path }) => !existsSync(path));
if (missing.length) {
  console.error(missing.map(({ area }) => `there is no src/areas/${area}/scenes.mjs`).join('\n'));
  process.exit(2);
}

const shots = process.env.VPC_SHOTS;
if (shots) mkdirSync(shots, { recursive: true });
const jobs = [];
for (const { area, path } of files) {
  const { scenes } = await import(pathToFileURL(path));
  for (const scene of scenes) {
    if (!scene.name.includes(process.env.VPC_ONLY ?? '')) continue;
    const size = scene.set?.size;
    if (!size || size === 'phone' || size.touch) jobs.push({ area, scene, sizes: HAND, touch: true });
    if (!size || (size !== 'phone' && !size.touch)) jobs.push({ area, scene, sizes: COMPUTER, touch: false });
  }
}
let faults = 0;
let looks = 0;

async function measure(page, cdp, size, picture) {
  const { width, height, font = 100, insets = {}, keyboard = false } = size;
  const edges = { top: 0, bottom: 0, left: 0, right: 0, ...insets };
  await cdp.send('Emulation.setSafeAreaInsetsOverride', { insets: edges });
  await page.evaluate(([percent, sides]) => {
    const { style } = document.documentElement;
    style.fontSize = percent === 100 ? '' : `${percent}%`;
    if (window.Telegram) for (const [side, px] of Object.entries(sides)) style.setProperty(`--tg-safe-area-inset-${side}`, `${px}px`);   // it tells them itself
  }, [font, edges]);
  await page.setViewportSize({ width, height });
  if (keyboard) {
    if (!await page.evaluate(focusField)) return null;
    await page.setViewportSize({ width, height: height - KEYBOARD });
  }
  await page.waitForTimeout(120);            // the app has measured itself and shows the field
  if (picture) await page.screenshot({ path: picture });
  return page.evaluate(misfits, keyboard);
}

/** One window for each scene: it changes its size, as a phone does that is turned. */
async function look(dist, { area, scene, sizes, touch }) {
  const name = area === 'core' ? scene.name : `${area}/${scene.name}`;
  const { width, height } = sizes[0];
  const now = await stage({ ...scene.set, dist, size: { width, height, touch, scale: 1 } });
  const wrong = new Map();
  const add = (what, where) => wrong.set(what, [...(wrong.get(what) ?? []), where]);
  try {
    await scene.do?.(now);
    await now.page.waitForTimeout(scene.wait ?? 450);
    const cdp = await now.page.context().newCDPSession(now.page);
    for (const size of sizes) {
      const where = `${size.width}x${size.height}${size.note ? ` ${size.note}` : ''}`;
      const found = await measure(now.page, cdp, size, shots && join(shots, `${name}-${where}.png`.replace(/[ /%]+/g, '-')));
      if (!found) continue;
      looks += 1;
      found.forEach((what) => add(what, where));
    }
  } catch (error) {
    add(`could not be looked at: ${String(error).split('\n')[0]}`, touch ? 'phone' : 'computer');
  }
  await now.close();
  faults += wrong.size;
  if (wrong.size) console.log(`${name}\n${[...wrong].map(([what, where]) => `   ${what}   [${where.join(', ')}]`).join('\n')}`);
}

await withBuild(areas, (dist) => inWindows(jobs, (job) => look(dist, job)));
console.log(faults ? `${faults} findings in ${looks} looks` : `nothing cut off, covered or too small in ${looks} looks`);
process.exitCode = faults ? 1 : 0;
