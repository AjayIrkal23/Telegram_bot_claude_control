// The pictures of a run: every scene at phone and computer, light and dark, the filled pages at four more sizes, and the controls
// from the presses. Each picture says which lines of the list it shows (`covers`), for the verdicts and the index.
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { plant } from '../faults.mjs';
import { asked, pageOf } from './judge.mjs';
import { inParts } from './parts.mjs';
import { ranSince, routeOf, seenOf, suits, wordsSeen } from '../world.mjs';

const USUAL = [['phone', 'light'], ['phone', 'dark'], ['desk', 'light'], ['desk', 'dark']];
const OTHER = [[{ width: 360, height: 780, touch: true }, 'light'], [{ width: 768, height: 1024, touch: true }, 'dark'],
  [{ width: 1024, height: 768 }, 'light'], [{ width: 1920, height: 1080 }, 'dark']];
const named = (size) => (typeof size === 'string' ? size : String(size.width));

/** The components of the list that a place "file:line:col" of `made` lies in. */
const componentsIn = (components, made) => {
  const seen = made.map((one) => one.split(':'));
  return components.filter((one) => seen.some(([file, line]) => file === one.file && Number(line) >= one.from && Number(line) <= one.to)).map((one) => one.place);
};

/** The names of the scenes that show a page filled: a scene of the area, or a state of its own. */
const filledOf = (states) => new Set(Object.entries(states).filter(([name]) => name.endsWith(':filled')).map(([name, state]) => state.scene ?? name.replace(':', '-')));

/** The lines `state:…` that a scene shows; the longest texts of a filled page are its state `longest`. */
export const statesOfScene = (states, scene) => Object.entries(states).flatMap(([name, state]) => {
  if (state.scene === scene || name.replace(':', '-') === scene) return [`state:${name}`];
  return name.replace(':filled', '-longest') === scene ? [`state:${name.replace(':filled', ':longest')}`] : [];
});

/**
 * `states`: of states.mjs `statesOf`; `components`: with `file`, `from`, `to`; `sites`: of list.mjs `scan`; `wanted`: how many
 * faults to plant; `kept`, `keep`, `due`: of a run in parts, where each scene is one piece.
 */
export async function shootStates({ scenes, open, dir, states, components = [], sites = [], root, wanted = 2, names = [], kept = {}, keep = () => {}, due = () => false }) {
  mkdirSync(dir, { recursive: true });
  const cells = kept.cells ?? [];
  const planted = kept.planted ?? [];
  const done = new Set(kept.done);
  let turn = kept.turn ?? 0;
  const filled = filledOf(states);
  // What runs without a control (a listener, a handler set by hand) is shown by the page on which it ran.
  const byKey = new Map(sites.filter((site) => !['jsx', 'link'].includes(site.type)).map((site) => [site.at, site.place]));
  const shoot = async (scene) => {
    for (const [size, theme] of [...USUAL, ...(filled.has(scene.name) ? OTHER : [])].filter(([one]) => suits(scene, one))) {
      // A scene that cannot be run has no picture; the presses say that as a fault of it (press.mjs), and the others are drawn.
      const shown = await open(scene, { size, theme }).catch((error) => console.log(`${scene.name}: not drawn: ${String(error.message).split('\n')[0]}`));
      if (!shown) continue;
      try {
        const { page } = shown;
        const drawn = componentsIn(components, (await seenOf(page)).map((made) => made.replace(`${root}/`, '')));
        const ran = (await ranSince(page, 0)).map((key) => byKey.get(key)).filter(Boolean);
        const where = pageOf(await routeOf(page));
        const path = join(dir, `${scene.name}-${named(size)}-${theme}.png`);
        await page.screenshot({ path, scale: 'css' });
        const shows = statesOfScene(states, scene.name);
        const cell = {
          pictures: [path], scene: scene.name, place: shows[0] ?? `page:${where}`, caption: `${scene.name}  ${named(size)} ${theme}`,
          text: await wordsSeen(page), covers: [...new Set([`page:${where}`, ...shows, ...drawn, ...ran])],
        };
        cells.push(cell);
        // Spread over the run, so that no sheet is all planted faults.
        turn += 1;
        if (planted.length < wanted && turn % 3 === 1) {
          const kind = await plant(page, planted.length, names);
          if (kind) {
            const faulted = join(dir, `planted-${planted.length}.png`);
            await page.screenshot({ path: faulted, scale: 'css' });
            planted.push({ ...cell, pictures: [faulted], original: path, planted: kind, covers: [] });
          }
        }
      } finally {
        await shown.close();
      }
    }
  };
  const units = scenes.map((scene) => [scene.name, () => shoot(scene)]);
  const left = await inParts(units, done, () => keep({ cells, planted, turn, done }), due);
  return { cells, planted, left };
}

export const PLATFORMS = ['android', 'ios', 'tdesktop', 'weba', 'webk'];

/**
 * The filled pages inside Telegram's five apps, each colour, checked by script: nothing wider than the screen, contrast, no error.
 * Returns the entries of qa/out/pictures/frames-<area>.json (one strip of five for each page and colour) and the faults.
 */
export async function shootFrames({ scenes, open, dir, states, tool, measure }) {
  mkdirSync(dir, { recursive: true });
  const filled = filledOf(states);
  const entries = [];
  const faults = [];
  let planted = 0;
  for (const scene of scenes.filter((one) => filled.has(one.name))) {
    for (const theme of ['light', 'dark']) {
      const pictures = [];
      let text = '';
      let where = '';
      let faulted = null;
      for (const platform of PLATFORMS) {
        const set = { ...scene.set, door: 'tg', frame: platform };               // with that client's bars, safe areas and colours
        const shown = await open({ ...scene, set }, { size: 'phone', theme });
        try {
          const { page } = shown;
          where = pageOf(await routeOf(page));
          text = await wordsSeen(page);
          if (await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)) faults.push(`${scene.name} ${platform} ${theme}: wider than the screen`);
          faults.push(...(await measure(page)).map((fault) => `${scene.name} ${platform} ${theme}: ${fault}`), ...shown.errors.map((line) => `${scene.name} ${platform} ${theme}: ${line}`));
          const path = join(dir, `${scene.name}-${platform}-${theme}.png`);
          await page.screenshot({ path, scale: 'css' });
          pictures.push(path);
          // Two strips of an area are also handed out with a fault in one of their frames: a pack needs them (batches.mjs).
          const kind = platform === PLATFORMS[0] && planted < 2 ? await plant(page, planted) : null;
          if (kind) {
            faulted = { kind, path: join(dir, `planted-${planted}.png`) };
            await page.screenshot({ path: faulted.path, scale: 'css' });
          }
        } finally {
          await shown.close();
        }
      }
      const file = `${scene.name}-${theme}-strip.png`;
      await tool.strip(pictures, join(dir, file));
      const entry = { file, place: `page:${where}`, text, what: `${scene.name} ${theme}: ${PLATFORMS.join(', ')}` };
      entries.push(entry);
      if (faulted) {
        const other = `planted-${planted}-strip.png`;
        await tool.strip([faulted.path, ...pictures.slice(1)], join(dir, other));
        entries.push({ ...entry, file: other, planted: faulted.kind });
        planted += 1;
      }
    }
  }
  return { entries, faults };
}

/**
 * One cell for each control (place, word and size): its first press, as before, pressed and after; and one more for a press
 * that shows a line of the list that no cell before it does (a key, a sheet). `items`: the list of the area.
 */
export function controlCells(presses, shots, items = []) {
  const components = items.filter((item) => item.kind === 'component');
  const questions = items.filter((item) => item.kind === 'question');
  const shownBy = (press) => [...new Set([
    press.place, ...press.places ?? [],
    ...press.sent.flatMap((one) => [`question:${one.id}`, ...questions.filter((item) => asked(item.place, one)).map((item) => item.place)]),
    ...componentsIn(components, press.drawn ?? []),
  ])];
  const [keys, shown] = [new Set(), new Set()];
  return presses.filter((one) => one.before && one.after).flatMap((press) => {
    const covers = shownBy(press);
    const key = `${press.place}|${press.label.replace(/\d+/g, '0')}|${press.size}`;
    if (keys.has(key) && covers.every((one) => shown.has(one))) return [];
    keys.add(key);
    covers.forEach((one) => shown.add(one));
    return [{
      pictures: [press.before, press.pressed, press.after].filter(Boolean).map((file) => join(shots, file)), crop: true,
      scene: press.scene, place: press.place, covers,
      // A press made while the PC refused or was gone says so: an error or a turning button is right there.
      caption: `"${press.label.slice(0, 30)}" ${press.how} ${press.size}${press.place?.startsWith('answer:') ? `, PC answers ${press.place.slice(7)}` : ''}: ${press.sent.map((one) => `${one.id} ${JSON.stringify(one.args)}`).join(', ') || 'nothing sent'}`,
      text: `${press.label}\n${press.text}`,
    }];
  });
}

/** A control's after-picture put beside another control: the third planted fault of visual-check.md 4. */
export const swapped = (cells) => cells.slice(0, -1).flatMap((cell, i) => {
  const other = cells.slice(i + 1).find((one) => one.place !== cell.place && one.pictures.length === cell.pictures.length);
  return other ? [{ ...cell, pictures: [...cell.pictures.slice(0, -1), other.pictures.at(-1)], original: cell.pictures.at(-1), planted: 'swap', covers: [] }] : [];
}).slice(0, 1);
