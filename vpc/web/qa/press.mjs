// Every control of an area is pressed (visual-check.md 2) and every state is measured for contrast:
//   node qa/press.mjs <area>   -> qa/out/<area>/presses.json, missing.json, contrast.json, shots/
// It ends with 75 when the time of one command was not enough: the same command then goes on (runtime/parts.mjs).
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { find, focusBack, focusSeen, handleOf, hows, perform, pressable } from './kinds.mjs';
import { pressArea } from './runtime/area.mjs';
import { faultsOf, pageOf, why } from './runtime/judge.mjs';
import { NOT_FINISHED, inParts, memoryOf, pieced } from './runtime/parts.mjs';
import { refusal } from './runtime/said.mjs';
import { takeStep } from './runtime/step.mjs';
import { drawnSince, picture, ranOf, ranSince, routeOf, seenOf, sentSince, settle, suits, wordsSeen, world } from './world.mjs';

export const ANSWER_MODES = ['refused', 'busy', 'need_phone', 'offline', 'lost'];
const DEEPEST = 3;

/**
 * @param open `(scene, {size, theme}) => {page, pcs, errors, close}`; `sites`: every control of the code (list.mjs `scan`);
 *   `own(file)`: whether a file is of the area; `shot`: the folder for pictures; `steps`: place -> how to reach it;
 *   `changes(id)`: whether an action changes something, so that what can come back is tried on it; `kept`, `keep`, `due`: of a
 *   run in parts, where each scene and step is one piece. `left` of the result says how many are still to do.
 */
export async function pressAll({ scenes, open, sites, own, root, shot, expect = {}, steps = {}, sizes = ['phone', 'desk'], measure, changes = () => true, log = () => {}, kept, keep = () => {}, due = () => false, overdue = () => false }) {
  mkdirSync(shot, { recursive: true });
  const norm = (key) => (key.startsWith(`${root}/`) ? key.slice(root.length + 1) : key);
  const byKey = new Map(sites.map((site) => [site.at, site]));
  const typed = new Map(sites.map((site) => [site.place, site]));
  const placeOf = (key) => byKey.get(norm(key))?.place ?? norm(key);
  const fileOf = (key) => byKey.get(norm(key))?.file ?? norm(key).split(':')[0];
  const belongs = (target) => target.around.some((made) => own(fileOf(made))) || target.keys.some((key) => own(fileOf(key)));
  const memory = memoryOf(kept);
  const { presses, contrast, done, tried, keyboard } = memory;
  const pieces = pieced(memory, keep);              // a scene that is longer than one command is cut behind a press

  const note = async (page) => {
    (await seenOf(page)).forEach((made) => done.seen.add(norm(made)));
    (await ranSince(page, 0)).forEach((key) => done.ever.add(placeOf(key)));
    done.pages.add(pageOf(await routeOf(page)));
  };

  /** One press on a fresh page. `chain`: the targets to open the sheet, then the one that is pressed; `asker`: the place that opened it. */
  async function press(scene, size, chain, how, { step, mode, act, asker } = {}) {
    const shown = await open(scene, { size });
    const { page, pcs = {}, errors = [] } = shown;
    try {
      if (step) await step(page, world(shown));
      for (const link of chain.slice(0, -1)) {
        const before = await find(page, link);
        if (!before) return null;
        const way = await handleOf(page, before.index);
        await (link.kind === 'hold' ? perform(page, way, 'hold', () => {}) : way[size === 'phone' ? 'tap' : 'click']({ timeout: 1500 })); // the PIN: a tap opens nothing
        await settle(page);
      }
      // A busy PC draws late: what is not there yet gets a second look.
      const target = await find(page, chain.at(-1)) ?? await page.waitForTimeout(1500).then(() => find(page, chain.at(-1)));
      if (!target) return null;
      const el = await handleOf(page, target.index);
      await el.scrollIntoViewIfNeeded({ timeout: 1500 }).catch(() => {});
      if (mode === 'offline') { pcs[act.pc].online = false; pcs[act.pc].drop(); await settle(page); }
      if (mode === 'lost') pcs[act.pc].loses = true;
      if (mode && !['offline', 'lost'].includes(mode)) pcs[act.pc].options.acts[act.id] = () => { throw { code: mode, msg: refusal(mode, act.pc) }; };
      const [names, words] = [[], []];
      const number = (memory.number += 1);
      const take = async (kind) => {
        const name = `${number}-${kind}.png`;
        await page.screenshot({ path: join(shot, name), scale: 'css' });
        names.push([kind, name]);
        words.push(await wordsSeen(page));
      };
      const ran = await ranOf(page);
      const sending = sentSince(pcs);
      const drawing = await drawnSince(page, root);
      const said = errors.length;
      const events = await page.evaluate(() => window.telegramEvents?.length ?? 0);
      const faults = [];
      const first = await picture(page);
      await page.waitForTimeout(150);
      const noisy = first !== await picture(page);
      const read = (text) => (noisy ? text.replace(/\d+/g, '0') : text);
      let start = read(await picture(page));
      await take('before');
      if (how === 'enter' && !await focusSeen(page, el)) faults.push('the focus of the keyboard is not seen');
      // A sheet that was not open before the press is a new one, also when it takes the place of another. And a control that keeps
      // the focus where it is, so that the phone's keyboard stays, is owed none when its sheet closes.
      await page.evaluate(() => {
        document.querySelectorAll('dialog[open]').forEach((one) => { one.__qaOld = true; });
        [window.__qaWas, window.__qaKept] = [document.activeElement, false];
        for (const type of ['pointerdown', 'mousedown']) addEventListener(type, (event) => { window.__qaKept ||= event.defaultPrevented; }, { once: true });
      });
      const newSheet = () => page.evaluate(() => [...document.querySelectorAll('dialog[open]')].some((one) => !one.__qaOld));
      // With the PC gone the page may rightly have taken the control away or made it grey: then nothing is pressed that could be dead.
      const greyed = () => el.evaluate((e) => !e.isConnected || e.matches(':disabled, [aria-disabled="true"]')).catch(() => true);
      let gone = mode === 'offline' && await greyed();
      let moved = false;                // what the first two arrows, or the first tap on a switch, changed before it was taken back
      await page.evaluate(() => { window.__same = true; }).catch(() => {});        // gone when a press loads the page anew
      try {
        await perform(page, el, how, async (walked) => {
          await take('pressed');
          if (walked) start = read(await picture(page));     // to a row the arrows walk: what counts is what the key after them does
          moved ||= (how === 'arrows' || how === 'back') && read(await picture(page)) !== start;
        });
      } catch (error) {
        gone ||= mode === 'offline' && (/not attached/.test(error.message) || await greyed());
        if (!gone) faults.push(`cannot be pressed: ${String(error.message).split('\n')[0]}${/intercepts/.test(error.message) ? ' (something lies over it)' : ''}`);
      }
      await settle(page, 300);
      // A button that loads the page anew: until the new page has run its script, nothing can tell what ran.
      await page.waitForFunction(() => window.__qa, null, { timeout: 5000 }).catch(() => {});
      // A page loaded anew is pictured as he has it a moment later: with its typeface, and the bars that come after 150 ms (kit/States.tsx).
      if (await page.evaluate(() => !window.__same).catch(() => false)) await page.evaluate(() => document.fonts.ready.then(() => {})).then(() => settle(page, 300)).catch(() => {});
      await take('after');
      const changed = moved || read(await picture(page)) !== start || await page.evaluate(() => window.telegramEvents?.length ?? 0) !== events;
      const keys = await ranSince(page, ran);
      const sent = sending();
      const places = [...new Set([...keys, ...(target.kind === 'link' || target.kind === 'summary' ? [target.made] : [])].filter(Boolean).map(placeOf))];
      // The press belongs to the most specific code that it ran: the last JSX handler (the usage, not the kit), of the area if there is one.
      const written = places.filter((one) => ['jsx', 'link'].includes(typed.get(one)?.type));
      // A question that Telegram draws runs no code of the page: its answer counts for the control that asked.
      const answered = written.length ? undefined : asker;
      const place = mode ? `answer:${mode}` : written.findLast((one) => own(typed.get(one).file)) ?? written.at(-1) ?? answered ?? places[0] ?? placeOf(target.made ?? '');
      const opened = await newSheet();
      let inside = [];
      if (opened && !mode) {
        inside = await pressable(page, belongs, chain.length);
        await page.keyboard.press('Escape');
        await settle(page);
        if (await newSheet()) faults.push('the sheet does not close with Escape');
        else if (!await el.evaluate(focusBack)) faults.push('the focus does not come back when the sheet closes');
      }
      await note(page);
      places.forEach((one) => done.ran.add(one));
      done.sent.push(...sent.map((one) => ({ ...one, asked: chain.length > 1 || opened, changes: changes(one.id) })));
      // "Cancel" of such a question sends nothing and counts for the same control as "yes": neither has to send.
      const seen = { how, sent, ran: keys, changed, off: target.off || gone || target.rests, kind: target.kind, console: errors.slice(said), opened: opened || Boolean(answered), places, place, faults };
      const judged = faultsOf(seen, mode ? { [place]: sent } : expect);
      // `text`: what a looker can read off these pictures, of each of them (verdicts.mjs); `places`, `drawn`: what they show of the list.
      const record = { place, scene: scene.name, size, how, label: target.label, sent, dead: judged.dead, console: seen.console, faults: judged.faults, places, drawn: await drawing(), text: words.join('\n'), ...Object.fromEntries(names) };
      presses.push(record);
      return { place: record.place, inside, sent };
    } finally {
      await shown.close();
    }
  }

  async function walk(scene, size, chain, extra = {}) {
    const target = chain.at(-1);
    // Enter and Space are tried once for each piece of code; of further rows that run it, the click is enough.
    const code = `${target.kind}|${target.made}|${target.keys}`;
    const worked = keyboard.has(code);
    const ways = hows(target, size === 'phone').filter((one) => !worked || !['enter', 'space'].includes(one));
    // Only once the keys were really tried: the phone, which is pressed first, has none.
    if (ways.includes('enter') || ways.includes('space')) keyboard.add(code);
    for (const how of ways) {
      const from = Date.now();
      const once = (mode, act) => pieces.press([size, ...chain.map((one) => one.sig), how, mode].join(' '), () => press(scene, size, chain, how, { ...extra, mode, act }));
      const result = await once();
      if (!result) { log(`${scene.name}: "${target.label}" is gone on a fresh page`); return; }
      log(`  ${size} ${'> '.repeat(chain.length - 1)}${target.kind} "${target.label}" ${how} ${Date.now() - from}ms`);
      const [act] = result.sent;
      if (act && !memory.answered && how !== 'early' && changes(act.id)) {
        memory.answered = true;
        for (const mode of ANSWER_MODES) if (await once(mode, act)) done.answers.add(`answer:${mode}`);
      }
      if (chain.length >= DEEPEST) continue;
      for (const next of result.inside) {
        const id = `${size}|${chain.length}|${next.sig}`;
        if (tried.has(id) && !scene.again) continue;
        tried.add(id);
        await walk(scene, size, [...chain, next], { ...extra, asker: result.place });
      }
    }
  }

  const visit = async (scene, size, step, only) => {
    const shown = await open(scene, { size });
    let found;
    let stepped;
    try {
      if (step) stepped = await takeStep(shown, step, { place: only, scene, size, number: (memory.number += 1), shot, root, placeOf, expect });
      await note(shown.page);
      found = await pressable(shown.page, belongs, 0);
    } finally {
      await shown.close();
    }
    const wanted = found.filter((t) => !only || t.keys.some((key) => placeOf(key) === only) || placeOf(t.made ?? '') === only);
    // The shortcut list is data and public/ is outside the build, so no listener of such a line can ever run. A step is its proof:
    // it throws when it does not see what the key or the link does, and for a key some listener of the app has to run.
    const outside = typed.get(only)?.type === 'shortcut' ? stepped?.places.length : only?.startsWith('public/');
    const ran = stepped?.places.includes(only);
    // A step that ran the listener counts for it, also where its element is pressed: no press takes a finger away as a phone does.
    if (stepped && !stepped.faults.length && (ran || outside)) {
      done.ever.add(only);
      done.ran.add(only);
      presses.push(stepped);
    } else if (ran) presses.push(stepped);                        // what went wrong in a step is said, not dropped
    for (const target of wanted) {
      const id = `${size}|0|${target.sig}`;
      // `again`: a scene that only differs in what stands behind the same buttons (the fingerprint switched on) is pressed whole.
      if (tried.has(id) && !only && !scene.again) continue;
      tried.add(id);
      await walk(scene, size, [target], { step });
    }
  };

  // A scene that cannot be run is a fault of that scene, and the others are pressed all the same.
  const inScene = (scene) => pieces.unit(scene.again ? due : overdue, () => wholeScene(scene), (error) => {
    presses.push({ place: `scene:${scene.name}`, scene: scene.name, size: '', how: 'open', label: '', sent: [], dead: false, faults: [`the scene cannot be run: ${why(error)}`] });
  });
  const wholeScene = async (scene) => {
    log(`scene ${scene.name}`);
    const fit = sizes.filter((size) => suits(scene, size));
    if (!scene.still) for (const size of fit) await visit(scene, size);
    for (const theme of measure ? ['light', 'dark'] : []) {
      for (const size of fit) {
        const shown = await open(scene, { size, theme });
        try {
          await note(shown.page);
          for (const fault of await measure(shown.page)) contrast.push({ scene: scene.name, size, theme, fault });
        } finally {
          await shown.close();
        }
      }
    }
  };
  // What no scene shows is reached by a step of its own, from the first scene or from the one that the step names.
  const byStep = async (place, step) => {
    const scene = step.scene ? scenes.find((one) => one.name === step.scene) : scenes[0];
    for (const size of done.ran.has(place) ? [] : sizes.filter((one) => !scene || suits(scene, one))) {   // that it ran while a scene was set up is no press
      await (scene ? visit(scene, size, step, place) : Promise.reject(new Error(`there is no scene "${step.scene}"`))).catch((error) => {
        presses.push({ place, scene: scene?.name ?? step.scene, size, how: 'step', label: '', sent: [], dead: false, faults: [`the step cannot be taken: ${why(error)}`] });
      });
    }
  };
  const units = [
    ...scenes.map((scene) => [`scene ${scene.name}`, () => inScene(scene)]),
    ...Object.entries(steps).map(([place, step]) => [`step ${place}`, () => pieces.unit(null, () => byStep(place, step))]),
  ];
  const left = await inParts(units, memory.units, () => keep(memory), due);
  return { presses, contrast, done, left };
}

export { pressArea };

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  if (!process.argv[2]) throw new Error('node qa/press.mjs <area>');
  const found = await pressArea(process.argv[2]);
  process.exitCode = found.left ? NOT_FINISHED : found.ok ? 0 : 1;
}
