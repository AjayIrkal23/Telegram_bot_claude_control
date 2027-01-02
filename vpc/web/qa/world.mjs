// The stage of a run: the qa build, a scene of an area opened with its fake PCs, and what a press is judged by.
import { execFile } from 'node:child_process';
import { join } from 'node:path';
import { promisify } from 'node:util';
import { WEB } from './list.mjs';

/** Builds the page with the marks of the check into `dir`. `root`: another folder with its own `index.html` and `src/`. */
export async function build(dir, root) {
  await promisify(execFile)(join(WEB, 'node_modules/.bin/vite'), ['build', '--bypass-lock', '--config', join(WEB, 'qa/vite.config.ts'), '--outDir', dir, '--emptyOutDir', '--logLevel', 'warn'],
    { cwd: WEB, maxBuffer: 1 << 24, env: { ...process.env, ...(root ? { QA_ROOT: root } : {}) } });
  return dir;
}

/** Waits until nothing in the page has changed for `quiet` ms. */
export const settle = (page, quiet = 400, most = 3000) => page.evaluate(([still, limit]) => new Promise((done) => {
  let timer = setTimeout(end, still);
  const watch = new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(end, still); });
  const last = setTimeout(end, limit);
  watch.observe(document.documentElement, { subtree: true, childList: true, attributes: true, characterData: true });
  function end() { watch.disconnect(); clearTimeout(timer); clearTimeout(last); done(); }
}), [quiet, most]).catch(() => {});

/** All that he could see changed: the words, the classes, the fields, the open sheets and how far each box is scrolled. */
export const picture = (page) => page.evaluate(() => [
  location.pathname, JSON.stringify(history.state), document.body.innerHTML, [...document.querySelectorAll('input, textarea, select')].map((e) => `${e.value}${e.checked}`).join(),
  document.querySelectorAll('dialog[open], :popover-open').length, [...document.querySelectorAll('*')].map((e) => e.scrollTop + e.scrollLeft).filter(Boolean).join(),
].join('\n'));

/**
 * The words that can be read off the page, the `text` of a picture: what lies on top first (an open sheet, also Telegram's popup,
 * which stands outside the body), so that no limit loses it, then the body, the bars that Telegram draws around it, and what stands
 * in the fields. Never a password, shown or not. A terminal that the graphics card draws is a canvas: its lines are not in it.
 */
export const wordsSeen = (page) => page.evaluate(() => {
  const seen = (e) => e.checkVisibility({ visibilityProperty: true, opacityProperty: true });
  const top = [...document.querySelectorAll('dialog[open], :popover-open')];
  const around = [...document.documentElement.children].filter((e) => ![document.head, document.body, ...top].includes(e));
  const fields = [...document.querySelectorAll('input, textarea, select')]
    .filter((e) => seen(e) && !/password/.test(`${e.type} ${e.autocomplete}`) && !['checkbox', 'radio', 'hidden', 'file', 'range', 'color'].includes(e.type))
    .map((e) => (e.selectedOptions ? [...e.selectedOptions].map((one) => one.text).join(' ') : e.value || e.placeholder));
  return [...[...top, document.body, ...around].filter(seen).map((e) => e.innerText), ...fields].join('\n').slice(0, 20_000);
});

/** Every action that the fake PCs ran, in the form of qa/expect: which PC, which action, what with. */
export const sentOf = (pcs) => Object.values(pcs ?? {}).flatMap((fake) => fake.ran.map(({ act, args }) => ({ pc: fake.pc.name, id: act, args })));

/** Marks what the fake PCs have run; the function that comes back gives what they ran after that. */
export function sentSince(pcs) {
  const marks = Object.values(pcs ?? {}).map((fake) => [fake, fake.ran.length]);
  return () => marks.flatMap(([fake, from]) => fake.ran.slice(from).map(({ act, args }) => ({ pc: fake.pc.name, id: act, args })));
}

/** The elements that are drawn for the first time from now on, as "file:line:col" below `root`: what a sheet or a row brought. */
export async function drawnSince(page, root) {
  const before = new Set(await seenOf(page));
  return async () => (await seenOf(page)).filter((made) => !before.has(made)).map((made) => made.replace(`${root}/`, ''));
}

export const ranOf = (page) => page.evaluate(() => window.__qa?.ran.length ?? 0);
export const ranSince = (page, from) => page.evaluate((start) => window.__qa?.ran.slice(start) ?? [], from).catch(() => []);
export const seenOf = (page) => page.evaluate(() => [...(window.__qa?.seen ?? [])]).catch(() => []);
export const routeOf = (page) => page.evaluate(() => (history.state?.path ?? []).slice(1).join('/')).catch(() => '');

const touches = (size) => size === 'phone' || Boolean(size?.touch);

/** `set.size` keeps a scene on the phone or on a computer, as in fit.mjs: what it does there has no button on the other. */
export const suits = (scene, size) => !scene.set?.size || touches(scene.set.size) === touches(size);

/**
 * What is measured or read off a clock is other in every run, and a verdict stays with the pixels: the answer time of the foot
 * line, "since when" and the time of old values stand still, so that one state is one picture.
 */
export const steady = (page) => page.evaluate(() => {
  const still = () => {
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walk.nextNode(); node; node = walk.nextNode()) {
      const now = node.nodeValue.replace(/, \d+ ms$/, ', 5 ms')
        .replace(/(does not answer since |Last seen at |Load at |^ ?at )\d\d:\d\d/i, (_, words) => `${words}09:41`);
      if (now !== node.nodeValue) node.nodeValue = now;
    }
  };
  new MutationObserver(still).observe(document.body, { subtree: true, childList: true, characterData: true });
  still();
}).catch(() => {});

// Most computers draw one pixel for one, and a canvas is drawn otherwise there (a terminal draws faint text at half strength).
// At two, a terminal is not drawn by the graphics card in the headless browser: one size of a computer is drawn as such a computer draws it.
const dense = (size) => (size?.width === 1024 && !size.touch ? { ...size, scale: 1 } : size);

/** Opens a scene: `set` for the stage, then `wait` and what it does with the page (`do`). A size of its own it keeps. */
export async function openScene(stage, dist, scene, { size = 'phone', theme = 'light' } = {}) {
  const shown = await stage({ ...scene.set, dist, size: dense(scene.set?.size?.width ? scene.set.size : size), theme });
  try {
    await steady(shown.page);
    await shown.page.waitForTimeout(scene.wait ?? 300);
    await scene.do?.(shown, world(shown));
    await settle(shown.page);
  } catch (error) {
    await shown.close();                                              // else the page stays open until the run ends
    throw error;
  }
  return shown;
}

/** What a step or a state gets besides the page (contracts 30.6). */
export const world = (shown) => ({ page: shown.page, pcs: shown.pcs, sent: () => sentOf(shown.pcs), settle: () => settle(shown.page) });
