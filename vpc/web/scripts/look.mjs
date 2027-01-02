// Photographs screens from a one-shot production build, in Chrome, with fake PCs. No server; everything ends with
// the command.   node scripts/look.mjs <areas|none|all> <scenes.mjs> <output folder> [part of a scene's name]
// A scenes file exports `scenes`: [{ name, set, do, wait }]. `set` goes to `stage()` (stage.mjs), `do(stage)` clicks to the state
// that is to be seen. A scene without `set.size` or `set.theme` is taken on the phone and on the desk, light and dark.
// The report names contrast as it is painted (contrast.mjs), what the skill `ui-floor-check` measures besides, labels over two
// lines, and every line that the console printed. All the sizes of a phone are looked at by fit.mjs.
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { inWindows, web, withBuild } from './built.mjs';
import { contrast } from './contrast.mjs';
import { stage } from './stage.mjs';

const [areas, file, out, only = ''] = process.argv.slice(2);
if (!file || !out) {
  console.error('node scripts/look.mjs <areas|none|all> <scenes.mjs> <output folder> [part of a name]');
  process.exit(2);
}
const wanted = areas.split(',').filter((area) => area && area !== 'none');
const absent = wanted.filter((area) => area !== 'all' && !existsSync(join(web, 'src/areas', area, 'index.tsx')));
if (absent.length) {         // the app would be built without it and every picture would show another page
  console.error(absent.map((area) => `there is no src/areas/${area}/index.tsx`).join('\n'));
  process.exit(2);
}
const measure = [join(homedir(), '.claude/skills/ui-floor-check/scripts/measure.js')].filter(existsSync)
  .map((path) => readFileSync(path, 'utf8').trim().replace(/;$/, ''))[0];
const { scenes } = await import(pathToFileURL(resolve(file)));
let [failed, dim, marked] = [0, 0, 0];

/** Buttons whose label itself runs over two lines. The skill counts an icon over its label too, so its `wrapped` is replaced. */
function brokenLabels() {
  const found = [];
  for (const button of document.querySelectorAll('button')) {
    const name = button.innerText.replace(/\s+/g, ' ').slice(0, 40);
    if (name.length > 26 || !button.checkVisibility()) continue;      // a row or a card, which may have several lines
    const range = document.createRange();
    const walk = document.createTreeWalker(button, NodeFilter.SHOW_TEXT);
    for (let node = walk.nextNode(); node; node = walk.nextNode()) {
      range.selectNodeContents(node);
      if (new Set([...range.getClientRects()].map(({ top }) => Math.round(top))).size > 1) found.push(name);
    }
  }
  return found;
}

/**
 * Runs in the page: the drag edges that can be taken hold of beside the line of 1 px that is drawn, by their `::before` or `::after`. The
 * skill measures the line. A finger needs its least of 24 px; a mouse is more exact, and 12 px are a usual grip.
 */
function heldEdges() {
  const least = matchMedia('(pointer: coarse)').matches ? 24 : 12;
  return [...document.querySelectorAll('[role=separator][tabindex][aria-label]')].filter((el) => {
    const { left, top, width, height } = el.getBoundingClientRect();
    const across = width < height;
    const [dx, dy] = across ? [least / 2 - 1, 0] : [0, least / 2 - 1];
    const hit = (side) => document.elementFromPoint(left + width / 2 + side * dx, top + height / 2 + side * dy) === el;
    if (hit(0)) return hit(-1) && hit(1);
    // Under an open sheet or menu not even the line can be hit: there the wider one says by its own measure.
    return ['::before', '::after'].some((side) => parseFloat(getComputedStyle(el, side)[across ? 'width' : 'height']) >= least);
  }).map((el) => el.getAttribute('aria-label').trim().slice(0, 40));
}

async function take(dist, { scene, size, theme }) {
  const name = `${scene.name}-${typeof size === 'string' ? size : size.width}-${theme}`;
  const said = [];
  let now;
  try {
    now = await stage({ ...scene.set, dist, size, theme });
    await scene.do?.(now);
    await now.page.waitForTimeout(scene.wait ?? 450);
    await now.page.screenshot({ path: join(out, `${name}.png`) });
    const weak = await contrast(now.page);              // before the other measures, which move the focus about
    // The skill tells focus by giving it: a field that opens with the cursor in it would seem to show nothing.
    await now.page.evaluate(() => document.activeElement?.blur());
    // The skill's own reading of contrast cannot see what lies behind a text on a picture or on glass.
    const { width: _width, contrast: _read, overImage: _unread, ...found } = measure ? await now.page.evaluate(`(${measure})()`) : {};
    const held = await now.page.evaluate(heldEdges);
    if (found.targets) found.targets = found.targets.filter((line) => !held.some((label) => line.includes(`"${label}": `)));
    const faults = { contrast: weak, ...found, wrapped: await now.page.evaluate(brokenLabels) };
    for (const [key, value] of Object.entries(faults)) {
      if (value.length) said.push(`   ${key}${Array.isArray(value) ? ` (${value.length})` : ''}: ${JSON.stringify(value).slice(0, 700)}`);
    }
    if (weak.length) dim += 1;
  } catch (error) {
    failed += 1;
    said.push(`   FAILED ${String(error).slice(0, 700)}`);
    await now?.page.screenshot({ path: join(out, `${name}-FAILED.png`) }).catch(() => {});
  }
  for (const line of new Set(now?.problems)) said.push(`   console: ${line.slice(0, 300)}`);
  if (said.length) marked += 1;
  console.log([`${said.length ? '!!' : 'ok'} ${name}`, ...said].join('\n'));
  await now?.close();
}

mkdirSync(out, { recursive: true });
const shots = scenes.filter(({ name }) => name.includes(only)).flatMap((scene) =>
  (scene.set?.size ? [scene.set.size] : ['phone', 'desk']).flatMap((size) =>
    (scene.set?.theme ? [scene.set.theme] : ['light', 'dark']).map((theme) => ({ scene, size, theme }))));
if (!shots.length) {          // a wrong name must not look like a clean run
  console.error(`no scene has "${only}" in its name`);
  process.exit(2);
}
const taken = shots.length;
await withBuild(wanted, (dist) => inWindows(shots, (shot) => take(dist, shot)));
// What the skill names besides is a hint that somebody has to judge; a text that nobody can read is a fault.
console.log(`${taken} pictures: ${failed} failed, ${dim} with too little contrast, ${marked} with something to read above (!!)`);
process.exitCode = failed || dim ? 1 : 0;
