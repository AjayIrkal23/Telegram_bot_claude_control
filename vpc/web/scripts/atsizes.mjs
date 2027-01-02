// The scenes of fit.mjs and one of them at every size of ui-shell.md 2.1: what misfits.mjs finds in each, and where, and what
// nobody can read (contrast.mjs).
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { runScenes } from '../qa/states.mjs';
import { world } from '../qa/world.mjs';
import { web } from './built.mjs';
import { contrast, still } from './contrast.mjs';
import { focusField, misfits } from './misfits.mjs';
import { stage } from './stage.mjs';

/** The scenes of one file and, where qa/states/<area>.mjs stands, the states that none of them shows (contracts 30.6). */
export async function scenesToFit(area, path) {
  const { scenes } = await import(pathToFileURL(path));
  if (!existsSync(join(web, 'qa/states', `${area}.mjs`))) return scenes;
  const states = (await runScenes(area)).filter(({ name }) => !scenes.some((scene) => scene.name === name));
  return [...scenes, ...states];
}

const KEYBOARD = 300;
const SETTLED = 120;            // by then the app has measured itself, and shows the field in which he types
// The table of the specification, and a tablet of 1024 px: there the layout for wide windows (from 960 px) has the least room.
export const HAND = [
  { width: 390, height: 844 }, { width: 360, height: 640 }, { width: 430, height: 932 }, { width: 640, height: 360 }, { width: 844, height: 390 },
  { width: 820, height: 1180 }, { width: 1180, height: 820 }, { width: 1024, height: 768 },
  { width: 390, height: 844, insets: { top: 47, bottom: 34 }, note: 'notch' }, { width: 844, height: 390, insets: { left: 47, right: 47 }, note: 'notch' },
  { width: 360, height: 640, font: 130, note: 'font 130 %' }, { width: 390, height: 844, font: 130, note: 'font 130 %' },
  { width: 360, height: 640, keyboard: true, note: 'keyboard' }, { width: 390, height: 844, keyboard: true, note: 'keyboard' },
];
export const COMPUTER = [{ width: 1440, height: 900 }, { width: 1280, height: 800 }];

/** The windows in which a scene is measured: `set.size` keeps it on the phone or on a computer, and one with a width of its own is seen there too. */
export function windowsOf({ set: { size } = {} }) {
  const own = size?.width ? [{ width: size.width, height: size.height, note: 'its own' }] : [];
  return [
    ...(!size || size === 'phone' || size.touch ? [{ sizes: [...own, ...HAND], touch: true }] : []),
    ...(!size || (size !== 'phone' && !size.touch) ? [{ sizes: [...own, ...COMPUTER], touch: false }] : []),
  ];
}

const sheets = () => document.querySelectorAll('dialog[open]:not([data-closing])').length;          // toasts are popovers and go by themselves
/** The app says for which band of widths it has drawn itself (core/state/size.ts). A page without that mark is not waited for. */
const banded = () => {
  const box = document.querySelector('#root [data-size]');
  return !box || box.dataset.size === (box.clientWidth >= 960 ? 'wide' : box.clientWidth >= 600 ? 'rail' : 'phone');
};
const frames = () => new Promise((done) => { requestAnimationFrame(() => requestAnimationFrame(done)); });

/** What is wrong at this size, or null when the size asks for a keyboard and the page has no field. The first and the last field are tried. */
async function measure({ page, cdp, frame }, size, picture) {
  const { width, height, font = 100, insets = {}, keyboard = false } = size;
  // A client of Telegram that the stage draws has said its own edges: no notch of a size stands over them.
  const edges = { top: 0, bottom: 0, left: 0, right: 0, ...(frame ? {} : insets) };
  await cdp.send('Emulation.setSafeAreaInsetsOverride', { insets: edges });
  await page.evaluate(([percent, sides]) => {
    const { style } = document.documentElement;
    style.fontSize = percent === 100 ? '' : `${percent}%`;
    if (sides && window.Telegram) for (const [side, px] of Object.entries(sides)) style.setProperty(`--tg-safe-area-inset-${side}`, `${px}px`);   // it tells them itself
  }, [font, frame ? null : edges]);
  await page.setViewportSize({ width, height });
  const look = async (named) => {
    // Until the app has drawn itself for the new width: on a busy PC that takes longer than any fixed time, and the layout of the
    // size before would be measured. After the five seconds it is measured all the same: whatever is wrong then is named. Then
    // until a sheet has come in (`still`): it would stand where it does not stay.
    await page.waitForFunction(banded, undefined, { timeout: 5000 }).catch(() => {});
    await page.waitForTimeout(SETTLED);
    await page.evaluate(still);
    if (named) await page.screenshot({ path: named });
    return page.evaluate(misfits, keyboard);
  };
  if (!keyboard) return look(picture);
  let found = null;
  for (const last of [false, true]) {
    if (!await page.evaluate(focusField, last)) break;
    await page.setViewportSize({ width, height: height - KEYBOARD });
    found = [...new Set([...found ?? [], ...await look(last ? undefined : picture)])];
    await page.setViewportSize({ width, height });
    // The app hears of it a frame late, and what it does then would hit the field that gets the cursor next: it is let go first.
    await page.evaluate(frames);
    await page.evaluate(() => document.activeElement?.blur?.());
    await page.waitForTimeout(SETTLED);
    await page.evaluate(still);
  }
  return found;
}

/**
 * One window for each scene: it changes its size, as a phone does that is turned. `name` names the pictures in the folder `shots`.
 * Answers the number of sizes measured, each fault with the sizes where it shows, and the sizes that could not be measured.
 */
export async function atSizes(dist, { name, scene, sizes, touch, read = true }, shots) {
  const windows = [];
  const open = async ({ width, height }) => {
    const now = await stage({ ...scene.set, dist, size: { width, height, touch, scale: 1 } });
    windows.push(now);
    await scene.do?.(now, world(now));
    await now.page.waitForTimeout(scene.wait ?? 450);
    return { page: now.page, cdp: await now.page.context().newCDPSession(now.page), frame: scene.set?.frame };
  };
  const wrong = new Map();
  const add = (what, where) => wrong.set(what, [...(wrong.get(what) ?? []), where]);
  const skipped = [];
  let looks = 0;
  try {
    let shown = await open(sizes[0]);
    const want = await shown.page.evaluate(sheets);
    for (const size of sizes) {
      const where = `${size.width}x${size.height}${size.note ? ` ${size.note}` : ''}`;
      const picture = shots && join(shots, `${name}-${where}.png`.replace(/[ /%]+/g, '-'));
      let found = await measure(shown, size, picture);
      // The app draws another tree in another band of widths (core/state/size.ts), and a page may close its sheet with it. Then the
      // page without the sheet would pass for the sheet: the scene is opened anew at this size.
      if (await shown.page.evaluate(sheets) < want) {
        try {
          shown = await open(size);
          found = await measure(shown, size, picture);
        } catch {
          skipped.push(where);
          continue;
        }
      }
      if (!found) continue;
      looks += 1;
      // What can be read is much the same at every size, and reading it is slow: once in each scene (`read`), at the first size.
      if (read && looks === 1) found = [...found, ...(await contrast(shown.page)).map((what) => `contrast: ${what}`)];
      found.forEach((what) => add(what, where));
    }
  } catch (error) {
    add(`could not be looked at: ${String(error).split('\n')[0]}`, touch ? 'phone' : 'computer');
  }
  // A page that broke shows a sentence and a button, which fit at every size: the scene would pass without having been seen.
  for (const line of new Set(windows.flatMap(({ errors }) => errors))) add(`reports an error: ${line.split('\n')[0].slice(0, 200)}`, touch ? 'phone' : 'computer');
  for (const now of windows) await now.close();
  return { looks, wrong, skipped };
}
