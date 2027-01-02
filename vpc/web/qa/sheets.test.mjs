// Sheets, packs and planted faults, with pictures made up here: at most 1,560 px, no picture below 0.75, a fault can be seen.
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { chromium } from '@playwright/test';
import { chrome } from '../scripts/chrome.mjs';
import { apart, handOut, mix } from './batches.mjs';
import { KINDS, plant } from './faults.mjs';
import { controlCells, statesOfScene, swapped } from './runtime/shoot.mjs';
import { EDGE, SMALLEST, areaOf, cellsFrom, composer, layout, main as drawList, shape } from './sheets.mjs';

test('no cell is drawn smaller than 0.75 and no sheet is larger than 1,560 px', () => {
  for (const [box, count] of [[{ w: 390, h: 844 }, 1], [{ w: 390, h: 844 }, 3], [{ w: 1440, h: 900 }, 3], [{ w: 1920, h: 1080 }, 1], [{ w: 1950, h: 844 }, 1]]) {
    const one = shape({ box, count });
    assert.ok(one.scale >= SMALLEST && one.w <= EDGE && one.h <= EDGE, JSON.stringify({ box, count, one }));
    assert.ok(one.keep >= 1);
  }
  assert.equal(shape({ box: { w: 390, h: 844 }, count: 3 }).keep, 3);
  assert.equal(shape({ box: { w: 1440, h: 900 }, count: 3 }).keep, 2, 'what does not fit is left out, never drawn smaller');
  assert.equal(layout(Array.from({ length: 4 }, () => shape({ box: { w: 1440, h: 900 }, count: 1 }))).length, 2, 'two desk pictures share a sheet');
  const sheets = layout(Array.from({ length: 40 }, () => shape({ box: { w: 390, h: 844 }, count: 1 })), 6);
  assert.ok(sheets.every((sheet) => sheet.w <= EDGE && sheet.h <= EDGE && sheet.cells.length <= 6));
  assert.equal(sheets.flatMap((sheet) => sheet.cells).length, 40);
});

test('a list of the chat makes packs of the area chat, with every place it covers and its planted copies', () => {
  const work = mkdtempSync(join(tmpdir(), 'vpc-qa-from-'));
  try {
    mkdirSync(join(work, 'chat'));
    const list = join(work, 'chat', 'pictures.json');
    writeFileSync(list, JSON.stringify([{ file: 'a.png', place: 'p', covers: ['p', 'q'], text: 'x', what: 'w' }, { file: 'b.png', place: 'p', covers: [], text: 'x', what: 'w', planted: 'cut' }]));
    const [real, other] = cellsFrom([list]);
    assert.equal(areaOf([list]), 'chat');
    assert.equal(areaOf([join(work, 'pictures', 'frames-core.json')]), 'frames');
    assert.deepEqual(real.covers, ['p', 'q']);
    assert.ok(!('planted' in real) && other.planted === 'cut');
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
});

const PAGE = `<!doctype html><meta name="viewport" content="width=device-width"><body style="font:16px sans-serif;margin:16px">
<h1>Overview of girni, the office server</h1><p>Updates wait for a restart</p>
<ul><li style="width:300px">Disk of the server, 98 of 100</li><li style="width:300px">Memory of the server, 101 of 126</li></ul>
<button style="padding:16px;width:160px">Restart now</button> <button style="padding:16px;width:160px">Lock the screen</button></body>`;

test('each planted fault changes at least 200 pixels, and the same picture has the same hash', { timeout: 60_000 }, async () => {
  const work = mkdtempSync(join(tmpdir(), 'vpc-qa-faults-'));
  const browser = await chromium.launch(chrome);
  const tool = await composer();
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 640 } });
    const shoot = async (name) => { const path = join(work, `${name}.png`); await page.screenshot({ path }); return path; };
    await page.setContent(PAGE);
    const original = await shoot('original');
    const differ = (one, other) => page.evaluate(async ([a, b]) => {
      const data = async (url) => {
        const image = await createImageBitmap(await (await fetch(url)).blob());
        const context = new OffscreenCanvas(image.width, image.height).getContext('2d');
        context.drawImage(image, 0, 0);
        return context.getImageData(0, 0, image.width, image.height).data;
      };
      const [x, y] = [await data(a), await data(b)];
      let count = 0;
      for (let i = 0; i < x.length; i += 4) if (x[i] !== y[i] || x[i + 1] !== y[i + 1] || x[i + 2] !== y[i + 2]) count += 1;
      return count;
    }, [one, other].map((file) => `data:image/png;base64,${readFileSync(file).toString('base64')}`));
    const planted = new Set();
    for (const [turn] of KINDS.entries()) {
      await page.setContent(PAGE);
      planted.add(await plant(page, turn, ['girni', 'mercy']));       // this PC, and the one whose name is wrong here
      const faulted = await shoot(`planted-${turn}`);
      assert.ok(await differ(original, faulted) >= 200, KINDS[turn]);
    }
    assert.deepEqual([...planted], KINDS);
    await page.setContent(PAGE);
    const [first, second, other] = await tool.measure([{ pictures: [original] }, { pictures: [await shoot('again')] }, { pictures: [join(work, 'planted-0.png')] }]);
    assert.equal(first.sha, second.sha);
    assert.notEqual(first.sha, other.sha);
  } finally {
    await tool.close();
    await browser.close();
    rmSync(work, { recursive: true, force: true });
  }
});

test('a cut is seen also on a short label in a wide button, never lands under a bar, and a fault that changes nothing is not claimed', { timeout: 60_000 }, async () => {
  const browser = await chromium.launch(chrome);
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 640 } });
    await page.setContent('<body><button style="width:360px;font:16px sans-serif;text-align:left"><span>Restart the computer</span></button></body>');
    const before = await page.screenshot();
    assert.equal(await plant(page, 0), 'cut');
    assert.ok(!before.equals(await page.screenshot()), 'the label is cut');
    await page.setContent('<body><p style="color:white;background:white">nobody can see these words</p></body>');
    assert.notEqual(await plant(page, 0), 'cut');
    // The first long text lies under a see-through bar, as a row of a phone page under its tabs: cut there, nobody sees it.
    await page.setContent('<body><span id="under" style="position:absolute;top:600px">firefox, the busiest program</span><span id="seen">Restart the computer now</span><nav style="position:fixed;bottom:0;left:0;right:0;height:60px;background:#fffb"></nav></body>');
    assert.equal(await plant(page, 0), 'cut');
    assert.deepEqual(await page.$$eval('span', (all) => all.map((one) => one.style.maxWidth !== '')), [false, true], 'the text in sight is cut');
  } finally {
    await browser.close();
  }
});

test('the two planted copies stand in halves of their own, at a place that follows from the picture', () => {
  const cells = Array.from({ length: 60 }, (_, i) => ({ sha: `${i}` }));
  const at = (planted) => planted.map((one) => mix(cells, planted).indexOf(one));
  const [first, second] = at([{ sha: '00000007' }, { sha: '0000000b' }]);
  assert.ok(first === 7 && second === 30 + 1 + 11, `${first} ${second}`);
  assert.deepEqual(at([{ sha: 'x' }]), [0]);
  assert.equal(mix([], [{ sha: '05' }]).length, 1);
});

test('a planted copy never lies in a pack with the picture it was made from, also when one pack held everything', () => {
  const cells = Array.from({ length: 10 }, (_, i) => ({ sha: `${i}`, caption: `page ${i}` }));
  const planted = [1, 3, 6, 8].map((i) => ({ ...cells[i], planted: 'cut' }));
  for (const groups of [[cells], [cells.slice(0, 5), cells.slice(5)]]) {
    const packs = apart(groups, planted);
    assert.equal(packs.length, 2);
    for (const pack of packs) {
      assert.equal(pack.two.length, 2);
      assert.deepEqual(pack.cells.filter((cell) => pack.two.some((one) => one.caption === cell.caption)), []);
    }
    assert.deepEqual(packs.flatMap((pack) => pack.cells.map(({ sha }) => sha)).sort(), cells.map(({ sha }) => sha), 'every picture is still looked at');
  }
  assert.equal(apart([cells], []).length, 1);
});

test('packs of 30 sheets hold two planted faults each, carry no words of the page, and hand out only what nobody judged', { timeout: 120_000 }, async () => {
  const out = mkdtempSync(join(tmpdir(), 'vpc-qa-packs-'));
  const browser = await chromium.launch(chrome);
  const tool = await composer();
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    const made = [];
    for (let i = 0; i < 6; i += 1) {
      await page.setContent(`<body style="font:40px sans-serif;background:hsl(${i * 50} 60% 80%)">Picture number ${i}</body>`);
      await page.screenshot({ path: join(out, `${i}.png`) });
      made.push({ pictures: [join(out, `${i}.png`)], sha: `s${i}`, place: 'p', scene: 'x', covers: ['p'], caption: `number ${i}`, text: `Picture number ${i}` });
    }
    const cells = Array.from({ length: 190 }, (_, i) => ({ ...made[i % 6], box: { x: 0, y: 0, w: 390, h: 844 }, sha: `s${i}` }));
    const planted = [1, 2, 3, 4].map((i) => ({ ...cells[i], planted: 'faint', original: cells[i].pictures[0] }));
    // One cell to a sheet, so that few pictures make more than one pack.
    const packs = await handOut(tool, cells.slice(0, 40), planted, out, { most: 1 });
    assert.equal(packs.length, 2);
    for (const pack of packs) {
      assert.ok(pack.sheets.length <= 30);
      assert.equal(pack.planted, 2);
      const json = readFileSync(join(pack.folder, `${pack.sheets[0]}.json`), 'utf8');
      assert.ok(!json.includes('text') && !json.includes('planted') && !json.includes('sha'), json);
      assert.ok(existsSync(join(pack.folder, `${pack.sheets[0]}.png`)));
    }
    writeFileSync(join(out, 'verdicts.json'), JSON.stringify(Object.fromEntries(cells.slice(0, 40).map((cell) => [cell.sha, { verdict: 'ok' }]))));
    assert.deepEqual(await handOut(tool, cells.slice(0, 40), planted, out), []);
  } finally {
    await tool.close();
    await browser.close();
    rmSync(out, { recursive: true, force: true });
  }
});

test('a control cell covers what its press ran, asked and drew, and a press that brings a new line gets its own', () => {
  const press = (label, more) => ({ place: 'row', label, size: 'desk', how: 'click', sent: [], scene: 's', text: 't', before: 'b.png', after: 'a.png', ...more });
  const items = [
    { place: 'question:power.off(force=true)', kind: 'question' }, { place: 'question:power.off(force=false)', kind: 'question' },
    { place: 'src/A.tsx#Sheet', kind: 'component', file: 'src/A.tsx', from: 10, to: 20 },
  ];
  const cells = controlCells([
    press('Off', { places: ['row', 'kit'] }),
    press('Off', { how: 'space', places: ['row'] }),
    press('Off', { how: 'enter', places: ['row', 'keys'] }),
    press('Now', { sent: [{ id: 'power.off', args: { force: true } }], drawn: ['src/A.tsx:12:4'] }),
  ], '/shots', items);
  assert.deepEqual(cells.map((cell) => cell.covers), [
    ['row', 'kit'], ['row', 'keys'], ['row', 'question:power.off', 'question:power.off(force=true)', 'src/A.tsx#Sheet'],
  ]);
});

test('a list drawn again keeps what a looker answered and nobody had read', { timeout: 120_000 }, async () => {
  const root = mkdtempSync(join(tmpdir(), 'vpc-qa-again-'));
  const browser = await chromium.launch(chrome);
  try {
    mkdirSync(join(root, 'chat'));
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await page.screenshot({ path: join(root, 'chat', 'a.png') });
    const list = join(root, 'chat', 'pictures.json');
    writeFileSync(list, JSON.stringify([{ file: 'a.png', place: 'p', text: 'x', what: 'the first page' }]));
    await drawList(['--from', list], root);
    const out = join(root, 'qa/out/chat');
    const [shown] = JSON.parse(readFileSync(join(out, 'packs/1/1.json'), 'utf8')).cells;
    writeFileSync(join(out, 'packs/1.jsonl'), JSON.stringify({ cell: shown.cell, reads: 'the first page', verdict: 'ok' }));
    await drawList(['--from', list], root);
    assert.deepEqual(Object.values(JSON.parse(readFileSync(join(out, 'verdicts.json'), 'utf8'))).map((one) => one.verdict), ['ok']);
  } finally {
    await browser.close();
    rmSync(root, { recursive: true, force: true });
  }
});

test('the longest texts of a filled page are its state longest', () => {
  const states = { 'overview:filled': { scene: 'overview' }, 'overview/cpu:filled': {}, 'overview:empty': { scene: 'quiet' } };
  assert.deepEqual(statesOfScene(states, 'overview'), ['state:overview:filled']);
  assert.deepEqual(statesOfScene(states, 'overview-longest'), ['state:overview:longest']);
  assert.deepEqual(statesOfScene(states, 'overview/cpu-longest'), ['state:overview/cpu:longest']);
  assert.deepEqual(statesOfScene(states, 'quiet'), ['state:overview:empty']);
});

test('the same picture is handed out once, and every line of it is still in cells.json', { timeout: 60_000 }, async () => {
  const out = mkdtempSync(join(tmpdir(), 'vpc-qa-same-'));
  const tool = await composer();
  const browser = await chromium.launch(chrome);
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await page.screenshot({ path: join(out, '0.png') });
    const cell = (covers) => ({ pictures: [join(out, '0.png')], box: { x: 0, y: 0, w: 390, h: 844 }, sha: 'same', place: covers, scene: covers, covers: [covers], caption: covers, text: '' });
    const [pack] = await handOut(tool, [cell('one'), cell('two')], [], out);
    assert.equal(JSON.parse(readFileSync(join(pack.folder, `${pack.sheets[0]}.json`), 'utf8')).cells.length, 1);
    assert.equal(JSON.parse(readFileSync(join(out, 'cells.json'), 'utf8')).length, 2);
    // Drawn again before anybody has read the pack: the looker's answer is kept, and the picture is not handed out twice.
    const [shown] = JSON.parse(readFileSync(join(pack.folder, `${pack.sheets[0]}.json`), 'utf8')).cells;
    writeFileSync(join(out, 'packs', `${pack.name}.jsonl`), JSON.stringify({ cell: shown.cell, reads: shown.caption, verdict: 'ok' }));
    assert.deepEqual(await handOut(tool, [cell('one'), cell('two')], [], out), []);
    assert.equal(JSON.parse(readFileSync(join(out, 'verdicts.json'), 'utf8')).same.verdict, 'ok');
  } finally {
    await tool.close();
    await browser.close();
    rmSync(out, { recursive: true, force: true });
  }
});

test('a control is one cell with before, pressed and after, and one gets the after of another', () => {
  const press = (place, label, more = {}) => ({ place, label, size: 'phone', how: 'tap', sent: [], scene: 's', text: 'words', before: `${place}-b.png`, after: `${place}-a.png`, ...more });
  const cells = controlCells([press('a', 'Lock'), press('a', 'Lock', { how: 'click' }), press('b', 'Screens off', { sent: [{ id: 'power.screen_off', args: {} }] })], '/shots');
  assert.equal(cells.length, 2);
  assert.deepEqual(cells[1].covers, ['b', 'question:power.screen_off']);
  assert.match(cells[1].caption, /power\.screen_off/);
  const [swap] = swapped(cells);
  assert.equal(swap.pictures.at(-1), '/shots/b-a.png');
  assert.equal(swap.planted, 'swap');
  // Pressed while the PC was gone: without this the looker takes the picture after it for another control's.
  const [gone] = controlCells([press('answer:offline', 'Lock')], '/shots');
  assert.match(gone.caption, /"Lock" tap phone, PC answers offline: nothing sent/);
});
