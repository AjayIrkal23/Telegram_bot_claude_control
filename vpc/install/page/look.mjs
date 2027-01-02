// Every page of the setup in every state (vpc/web/qa/states/setup.mjs), with the real web.py and Setup on a made-up PC: drawn
// at 360, 768 and 1440 px, light and dark, and measured (cut.mjs). Not shipped. From vpc/web:
//   node ../install/page/look.mjs [folder] [--press] [--only=state,state] [--way] [--jobs=24]
// --press  also presses each thing that can be pressed, with the mouse and with the keys alone, and compares what it does
//          with vpc/web/qa/expect/setup.json; then each sentence of the program was seen once (else exempt/setup.json says
//          why not), and each function of the page ran. --way  only the row of the owner's own PC.
// Without a folder the pictures go to qa/out/setup, with the list that `node qa/sheets.mjs --from` makes sheets of (cells.mjs).
// --terminal  instead of the page: the questions in a terminal of 60 and of 100 columns (fake_terminal.py).
import { spawnSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { states } from '../../web/qa/states/setup.mjs';
import { chrome } from '../../web/scripts/chrome.mjs';
import { bench, PHONE } from './bench.mjs';
import { cells } from './cells.mjs';
import { cut } from './cut.mjs';
import { controls, press } from './press.mjs';

const { chromium } = createRequire(new URL('../../web/package.json', import.meta.url))('playwright');
const QA = fileURLToPath(new URL('../../web/qa', import.meta.url));
const flags = Object.fromEntries(process.argv.slice(2).filter((one) => one.startsWith('--')).map((one) => one.slice(2).split('=')));
const folder = process.argv.slice(2).find((one) => !one.startsWith('--'));
const out = resolve(folder || join(QA, 'out/setup/pictures'));
const only = flags.only?.split(',');
const pressing = 'press' in flags;
const chosen = states.filter((one) => (!only || only.includes(one.id)) && (!('way' in flags) || one.way));
const SIZES = [[360, 780], [768, 900], [1440, 900]];
const read = (file) => JSON.parse(readFileSync(join(QA, file), 'utf8'));

const log = { faults: [], seen: new Set(), ran: new Map() };
const did = new Map();                              // page/label -> what a press did -> a state where it was seen
const looked = folder ? null : cells(out, chosen.length);          // the list for qa/sheets.mjs
let pictures = 0, presses = 0;
mkdirSync(out, { recursive: true });
if ('terminal' in flags) process.exit(spawnSync('python3', ['-B', fileURLToPath(new URL('fake_terminal.py', import.meta.url)), out], { stdio: 'inherit' }).status ?? 1);
const browser = await chromium.launch(chrome);

async function draw(desk, page, state) {
  for (const theme of ['light', 'dark']) {
    await page.emulateMedia({ colorScheme: theme });
    for (const [width, height] of SIZES) {
      await page.setViewportSize({ width, height });
      for (const one of await page.evaluate(cut)) desk.fault(`${state.id} ${width} ${theme}: ${one}`);
      const file = join(out, `${state.id}-${width}-${theme}`);
      const high = await page.evaluate(() => Math.ceil(document.querySelector('main').getBoundingClientRect().bottom + window.scrollY));
      // A bar that stays in view would lie in the middle of a long picture.
      const bar = (position) => page.evaluate((how) => [...document.querySelectorAll('.stays')].map((one) => { one.style.position = how; }).length, position);
      if (await bar('')) await page.screenshot({ path: `${file}-window.png` });
      await bar('static');
      await page.screenshot({ path: `${file}.png`, fullPage: true, clip: { x: 0, y: 0, width, height: Math.max(high, 200) } });
      await bar('');
      pictures += 1;
    }
  }
  await page.setViewportSize(PHONE);
}

const jobs = chosen.map((state) => ({ state }));
async function work(desk) {
  for (let job = jobs.shift(); job || busy > 0; job = jobs.shift()) {
    if (!job) {
      await new Promise((later) => setTimeout(later, 50));
      continue;
    }
    busy += 1;
    const { state, control, way } = job;
    let next = [], pressed = null;
    try {
      const page = await desk.open(state);
      await desk.seen(state.id);
      if (!control) {
        if (pressing && !state.look) next = (await controls(page)).flatMap((one) => ['mouse', 'keys'].map((each) => ({ state, control: one, way: each })));
        await draw(desk, page, state);
        await looked?.take(page, state, chosen.indexOf(state));
      } else {
        const key = `${await page.locator('main').getAttribute('data-page')}/${control.label}`;
        const found = await press(page, control, way, desk.sent);
        pressed = [key, found.did];
        if (found.fault) desk.fault(`${state.id}: ${key} (${way}): ${found.fault}`);
        if (found.did === 'nothing') desk.fault(`${state.id}: ${key} (${way}): dead`);
        await desk.seen(`${state.id} after ${control.label}`);
      }
    } catch (error) {
      desk.fault(`${state.id}${control ? ` ${control.label} (${way})` : ''}: stopped: ${error.message.split('\n').slice(0, 3).join(' | ')}`);
    }
    if (desk.done()) {
      jobs.push(...next);
      if (pressed) presses += 1;
      if (pressed?.[1] && pressed[1] !== 'nothing') did.set(pressed[0], (did.get(pressed[0]) || new Map()).set(pressed[1], state.id));
    } else {
      jobs.push(job);                               // the network of this PC changed meanwhile, which cuts every request
    }
    busy -= 1;
  }
}

/** Presses against expect/setup.json, both ways round. */
function compared() {
  const expected = read('expect/setup.json');
  for (const [key, all] of did) {
    for (const [one, where] of all) if (![expected[key] ?? []].flat().includes(one)) log.faults.push(`${key} does '${one}' in ${where}, which expect does not name`);
  }
  if (only || flags.way !== undefined) return;
  for (const key of Object.keys(expected)) {
    for (const one of [expected[key]].flat()) if (!did.get(key)?.has(one)) log.faults.push(`${key} never does '${one}', which expect names`);
  }
}

function sentences(words) {
  const exempt = read('exempt/setup.json');
  const all = [...log.seen];
  const seen = (one) => {
    const parts = one.split('{}').map((part) => part.replace(/\s+/g, ' ').trim()).filter((part) => part.length > 1);
    return all.some((text) => parts.every((part) => text.includes(part)));
  };
  let good = 0, left = 0;
  for (const [place, rows] of Object.entries(words)) {
    for (const one of rows) {
      if (seen(one)) good += 1;
      else if (exempt.sentences[one]) left += 1;
      else log.faults.push(`never seen (${place}): ${one}`);
    }
  }
  // file.js:offset -> the line where the function begins, as it is written
  const begins = (key) => {
    const [file, offset] = key.split(':'), text = readFileSync(join(fileURLToPath(new URL('.', import.meta.url)), file), 'utf8');
    const line = text.slice(0, offset).split('\n').length;
    return `${file}: ${text.split('\n')[line - 1].trim()}`;
  };
  const idle = [...log.ran].filter(([, count]) => !count).map(([key]) => begins(key)).filter((one) => !exempt.functions[one]);
  for (const key of idle) log.faults.push(`never ran: ${key}`);
  console.log(`${good} sentences of the program were seen, ${left} cannot stand on a page (exempt/setup.json); ${log.ran.size - idle.length} `
    + `of ${log.ran.size} functions of the page ran`);
}

let busy = 0;
const desks = await Promise.all(Array.from({ length: Number(flags.jobs || 24) }, () => bench(browser, log)));
try {
  await Promise.all(desks.map(work));
  const words = pressing && !only ? JSON.parse(await desks[0].tell('words')) : null;
  for (const desk of desks) await desk.close();
  looked?.write();
  if (pressing) {
    writeFileSync(join(out, 'did.json'), JSON.stringify(Object.fromEntries([...did].sort().map(([key, all]) => [key, [...all.keys()].sort()])), null, 1));
    compared();
  }
  if (words) sentences(words);
} finally {
  await browser.close();
}
console.log(`${chosen.length} states, ${pictures} pictures in ${out}, ${did.size} controls pressed ${presses} times`);
const faults = [...new Set(log.faults)].sort();
console.log(faults.length ? faults.join('\n')
  : `${pressing && !only ? 'no dead control, no sentence missing, ' : ''}nothing cut off, nothing in the console`);
process.exit(faults.length ? 1 : 0);
