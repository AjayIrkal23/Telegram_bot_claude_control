// Photographs screens from a one-shot production build, in the installed Chrome, with fake PCs. No server; everything ends with
// the command.   node scripts/look.mjs <areas|none|all> <scenes.mjs> <output folder> [part of a scene's name]
// A scenes file exports `scenes`: [{ name, set, do, wait }]. `set` goes to `stage()` (stage.mjs), `do(stage)` clicks to the state
// that is to be seen. A scene without `set.size` or `set.theme` is taken on the phone and on the desk, light and dark.
// The report names what the skill `ui-floor-check` measures, labels over two lines, and every line that the console printed. All
// the sizes of a phone are looked at by fit.mjs.
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { inWindows, withBuild } from './built.mjs';
import { stage } from './stage.mjs';

const [areas, file, out, only = ''] = process.argv.slice(2);
if (!file || !out) {
  console.error('node scripts/look.mjs <areas|none|all> <scenes.mjs> <output folder> [part of a name]');
  process.exit(2);
}
const measure = [join(homedir(), '.claude/skills/ui-floor-check/scripts/measure.js')].filter(existsSync)
  .map((path) => readFileSync(path, 'utf8').trim().replace(/;$/, ''))[0];
const { scenes } = await import(pathToFileURL(resolve(file)));
let failed = 0;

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

async function take(dist, { scene, size, theme }) {
  const name = `${scene.name}-${typeof size === 'string' ? size : size.width}-${theme}`;
  const now = await stage({ ...scene.set, dist, size, theme });
  const said = [];
  try {
    await scene.do?.(now);
    await now.page.waitForTimeout(scene.wait ?? 450);
    await now.page.screenshot({ path: join(out, `${name}.png`) });
    await now.page.evaluate(() => document.documentElement.style.setProperty('--ground', 'var(--page)'));       // it cannot measure letters over a picture
    const { width: _width, ...found } = measure ? await now.page.evaluate(`(${measure})()`) : {};
    const faults = { ...found, wrapped: await now.page.evaluate(brokenLabels) };
    for (const [key, value] of Object.entries(faults)) if (value.length) said.push(`   ${key}: ${JSON.stringify(value).slice(0, 700)}`);
  } catch (error) {
    failed += 1;
    said.push(`   FAILED ${String(error).slice(0, 700)}`);
    await now.page.screenshot({ path: join(out, `${name}-FAILED.png`) }).catch(() => {});
  }
  for (const line of new Set(now.problems)) said.push(`   console: ${line.slice(0, 300)}`);
  console.log([`${said.length ? '!!' : 'ok'} ${name}`, ...said].join('\n'));
  await now.close();
}

mkdirSync(out, { recursive: true });
const shots = scenes.filter(({ name }) => name.includes(only)).flatMap((scene) =>
  (scene.set?.size ? [scene.set.size] : ['phone', 'desk']).flatMap((size) =>
    (scene.set?.theme ? [scene.set.theme] : ['light', 'dark']).map((theme) => ({ scene, size, theme }))));
await withBuild(areas === 'none' ? [] : areas.split(','), (dist) => inWindows(shots, (shot) => take(dist, shot)));
process.exitCode = failed ? 1 : 0;
