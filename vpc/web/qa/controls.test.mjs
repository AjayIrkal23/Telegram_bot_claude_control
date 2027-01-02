// What the tool takes for a control, what it asks of one, and what it does when a scene or a PC does not play along.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { perform, targets } from './kinds.mjs';
import { missingOf } from './runtime/judge.mjs';
import { marked as page, showing, withPlanted } from './runtime/planted-run.mjs';
import { answeringWith } from './states.mjs';
import { openScene, steady } from './world.mjs';

// As the edge of the mouse area: a control that is pressed, with a handler for a finger that the phone takes away.
const TAKEN = page('<div id="edge" aria-label="edge" style="width:90px;height:40px">edge</div>', `
  const taken = Object.assign(() => window.__qa.ran.push('src/edge.tsx:2:1'), { __qa: ['src/edge.tsx:2:1'] });
  const edge = mark('edge', ['onPointerDown'], 'src/edge.tsx:1:1');
  edge.__reactProps$qa.onPointerCancel = taken;
  edge.addEventListener('pointercancel', taken);`);

test('a listener that no press can run counts by the step that ran it, though its element is pressed', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    const sites = ['down', 'taken'].map((name, i) => ({ place: `src/edge.tsx#${name}`, at: `src/edge.tsx:${i + 1}:1`, type: 'jsx', file: 'src/edge.tsx' }));
    const place = sites[1].place;
    const step = Object.assign((on) => on.evaluate(() => document.getElementById('edge').dispatchEvent(new PointerEvent('pointercancel'))), { scene: 'one' });
    const { presses, done } = await run({ sites, steps: { [place]: step }, open: () => showing(open, TAKEN) });
    assert.deepEqual(missingOf([{ place, kind: 'control', type: 'jsx' }], done), []);
    assert.ok(presses.some((one) => one.how === 'step' && one.place === place && !one.faults.length));
    assert.ok(presses.some((one) => one.label === 'edge' && one.how !== 'step'), 'the element is pressed as before');
  });
});

test('a step is taken although its listener already ran while the scene was set up', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    // As a file field that a scene fills before anything is pressed.
    const place = 'src/edge.tsx#taken';
    const sites = [{ place, at: 'src/edge.tsx:2:1', type: 'jsx', file: 'src/edge.tsx' }];
    const step = Object.assign((on) => on.evaluate(() => document.getElementById('edge').dispatchEvent(new PointerEvent('pointercancel'))), { scene: 'one' });
    const setUp = TAKEN.replace('</script>', "  edge.dispatchEvent(new PointerEvent('pointercancel'));\n</script>");
    const { done } = await run({ sites, steps: { [place]: step }, open: () => showing(open, setUp) });
    assert.deepEqual(missingOf([{ place, kind: 'control', type: 'jsx' }], done), []);
  });
});

// A row that draws a box round its own button, a box that only hears its fields, and lists at their end and not yet there.
const ROWS = page(`<div id="row"><button id="switch">Switch off</button></div>
  <div id="form" style="width:90px;height:30px"><input></div>
  <div id="short" style="width:90px;height:40px;overflow:auto">short</div>
  <div id="end" style="width:90px;height:40px;overflow:auto"><p style="height:200px">end</p></div>
  <div id="top" style="width:90px;height:40px;overflow:auto"><p style="height:200px">top</p></div>`, `
  const button = mark('switch', ['onClick'], 'src/kit/Row.tsx:2:1');
  const box = {};
  window.__qa.made.set(box, 'src/kit/Row.tsx:1:1');
  const caller = { onClick: Object.assign(() => {}, { __qa: ['src/areas/pcs/Paired.tsx:9:9'] }) };
  button.__reactFiber$qa = { return: { type: 'div', memoizedProps: box, return: { type: () => null, memoizedProps: caller, return: null } } };
  mark('form', ['onChange'], 'src/x.tsx:1:1');
  for (const id of ['short', 'end', 'top']) mark(id, ['onScroll'], 'src/x.tsx:2:1');
  document.getElementById('end').scrollTop = 500;`);

test('a row keeps the handler of its caller, a box that only hears is no control, and a list at its end has nothing to scroll', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ open }) => {
    const shown = await showing(open, ROWS);
    const found = await targets(shown.page);
    const named = (label) => found.find((one) => one.label === label);
    assert.ok(named('Switch off').keys.includes('src/areas/pcs/Paired.tsx:9:9'), JSON.stringify(named('Switch off').keys));
    assert.ok(!found.some((one) => one.made === 'src/x.tsx:1:1'), 'the box round the field');
    assert.deepEqual(['short', 'end', 'top'].map((label) => named(label).rests), [true, true, false]);
    await shown.close();
  });
});

test('keys for a row that cannot take the focus reach nothing else', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ open }) => {
    const { page: shown, close } = await showing(open, '<!doctype html><input type="checkbox" id="box"><div id="row">notes.txt</div>');
    await shown.focus('#box');
    await perform(shown, await shown.$('#row'), 'space', () => {});
    assert.equal(await shown.isChecked('#box'), false, 'the box that had the focus was left alone');
    await close();
  });
});

test('the words of the picture before a press are read too, and the folder that he is in rests', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    const html = page('<button id="here" aria-current="location">Downloads</button> <button id="go">Go</button> <p id="said">Words before</p>', `
      mark('here', ['onClick'], 'src/x.tsx:1:1');
      mark('go', ['onClick'], 'src/x.tsx:2:1').addEventListener('click', () => { document.getElementById('said').textContent = 'Words after'; });`);
    const { presses } = await run({ open: () => showing(open, html) });
    const { text } = presses.find((one) => one.label === 'Go' && one.how === 'click');
    assert.ok(text.includes('Words before') && text.includes('Words after'), text);
    assert.deepEqual(presses.filter((one) => one.label === 'Downloads' && one.dead), []);
  });
});

// The edge between two lists, as the code area draws it for a mouse: one pixel wide and hit in 13. Beside it a line that is only a line.
const LINES = page(`<style>#edge, #line { position: relative; width: 1px; height: 80px; margin-left: 40px; background: gray }
  #edge::before { content: ''; position: absolute; inset: 0 -6px }</style><div id="edge" aria-label="edge"></div><div id="line" aria-label="line"></div>`, `
  for (const id of ['edge', 'line']) mark(id, ['onPointerDown', 'onPointerMove'], 'src/x.tsx:1:1');`);

test('a line that a pointer finds beside it is a control, however thin it is drawn', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ open }) => {
    const shown = await showing(open, LINES);
    assert.deepEqual((await targets(shown.page)).map((one) => one.label), ['edge']);
    await shown.close();
  });
});

// As the sign-in code: what stands in a field must not be printed above a picture as the name of the control.
const CODE = page('<label for="code">Sign-in code</label><input id="code" value="ABCD-1234">', "mark('code', ['onChange'], 'src/x.tsx:1:1');");

test('a field is named by its label, not by what it holds', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ open }) => {
    const shown = await showing(open, CODE);
    assert.deepEqual((await targets(shown.page)).map((one) => one.label), ['Sign-in code']);
    await shown.close();
  });
});

// As the PIN: a button that has to be held opens a sheet, and what stands in it has to be pressed too.
const HELD = page('<button id="hold">Hold to open</button><dialog id="pad"><button id="seven">Seven</button></dialog>', `
  let waits;
  const hold = mark('hold', ['onPointerDown'], 'src/x.tsx:1:1');
  hold.addEventListener('pointerdown', () => { waits = setTimeout(() => document.getElementById('pad').showModal(), 500); });
  hold.addEventListener('pointerup', () => clearTimeout(waits));
  mark('seven', ['onClick'], 'src/x.tsx:2:1').addEventListener('click', (event) => { event.target.textContent = 'Said'; });`);

test('a button that has to be held is held on the way to what it opens', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    const { presses } = await run({ open: () => showing(open, HELD) });
    assert.ok(presses.some((one) => one.label === 'Seven'), JSON.stringify(presses.map((one) => `${one.label} ${one.how}`)));
  });
});

// A switch that goes grey while its PC thinks, and the PC then asks: the question lies over the switch.
const ASKS = page('<button role="switch" aria-checked="false" id="slow">slow</button><dialog id="sure">Sure?</dialog>', `
  mark('slow', ['onClick'], 'src/x.tsx:1:1');
  const [slow, sure] = [document.getElementById('slow'), document.getElementById('sure')];
  slow.addEventListener('click', () => { slow.disabled = true; setTimeout(() => sure.showModal(), 600); });
  sure.addEventListener('close', () => { slow.disabled = false; slow.focus(); });`);

test('a question that comes late over a switch leaves nothing to switch back', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    const { presses } = await run({ sizes: ['phone'], open: () => showing(open, ASKS) });
    assert.deepEqual(presses.filter((one) => one.how === 'back').flatMap((one) => one.faults), []);
  });
});

// A switch that stands in a sheet, and its question in a second sheet over that one (as "Administrator" of a user).
const STACKED = page('<dialog id="user"><button role="switch" aria-checked="false" id="admin">Administrator</button></dialog><dialog id="sure">Sure?</dialog>', `
  mark('admin', ['onClick'], 'src/x.tsx:1:1').addEventListener('click', () => document.getElementById('sure').showModal());
  document.getElementById('user').showModal();`);

test('a question over the sheet that the switch stands in leaves nothing to switch back either', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    const { presses } = await run({ sizes: ['phone'], open: () => showing(open, STACKED) });
    assert.deepEqual(presses.filter((one) => one.how === 'back').flatMap((one) => one.faults), []);
    assert.ok(presses.some((one) => one.how === 'back'), 'the switch was pressed');
  });
});

test('a button that goes grey with the PC gone is not a button that cannot be pressed', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    const opened = async () => {
      const shown = await open();
      const fake = { pc: { name: 'here' }, ran: [], online: true, options: { acts: {} }, drop: () => shown.page.evaluate(() => { document.getElementById('lock').disabled = true; }) };
      await shown.page.exposeFunction('qaSend', () => { fake.ran.push({ act: 'power.lock', args: {} }); });
      await shown.page.setContent(page('<button id="lock" onclick="window.qaSend()">Lock</button>', "mark('lock', ['onClick'], 'src/x.tsx:1:1');"));
      return { ...shown, pcs: { here: fake } };
    };
    const { presses, done } = await run({ open: opened });
    assert.ok(done.answers.has('answer:offline'));
    assert.deepEqual(presses.filter((one) => one.place === 'answer:offline').flatMap((one) => one.faults), []);
  });
});

test('a scene that cannot be run is a fault of that scene, and the next one is pressed', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    const { presses } = await run({ scenes: [{ name: 'broken' }, { name: 'one' }], open: (scene) => (scene.name === 'broken' ? Promise.reject(new Error('no such tile')) : open()) });
    assert.deepEqual(presses.filter((one) => one.scene === 'broken').flatMap((one) => one.faults), ['the scene cannot be run: no such tile']);
    assert.ok(presses.some((one) => one.scene === 'one' && one.label === 'Save'));
  });
});

test('a control that a busy PC draws late is pressed all the same', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    let opened = 0;
    const late = () => showing(open, page('<div id="box"></div>', `setTimeout(() => {
      document.getElementById('box').innerHTML = '<button id="far">Far</button>';
      mark('far', ['onClick'], 'src/x.tsx:1:1').addEventListener('click', (event) => { event.target.textContent = 'Said'; });
    }, ${(opened += 1) === 1 ? 0 : 900});`));
    const { presses } = await run({ open: late });
    assert.ok(presses.some((one) => one.label === 'Far' && one.how === 'click' && !one.dead));
  });
});

test('each opening of a scene reads its PCs anew', () => {
  let count = 0;
  const made = answeringWith({ 'a.b': 1 })({ path: ['here'], get pcs() { count += 1; return { here: { count } }; } });
  const [first, second] = [{ ...made }.pcs.here, { ...made }.pcs.here];
  assert.notEqual(first.count, second.count);
  assert.deepEqual(first.acts, { 'a.b': 1 });
});

test('the answer time of the foot line and "since when" stand still, so that one state is one picture', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ open }) => {
    const shown = await showing(open, `<!doctype html><body><span>mercy, 27 ms</span> <span id="gone">mercy does not answer since 20:05</span>
      <span>Last seen at 20:05. Try now.</span> <span>Load at 20:05</span> <span>at 20:05</span> <span>mercy restarts at 15:37</span>`);
    await steady(shown.page);
    await shown.page.evaluate(() => document.body.appendChild(Object.assign(document.createElement('b'), { textContent: 'girni, 134 ms' })));
    assert.deepEqual(await shown.page.evaluate(() => [...document.querySelectorAll('span, b')].map((one) => one.textContent)),
      ['mercy, 5 ms', 'mercy does not answer since 09:41', 'Last seen at 09:41. Try now.', 'Load at 09:41', 'at 09:41', 'mercy restarts at 15:37', 'girni, 5 ms']);
    await shown.close();
    // And a scene whose own steps fail closes its page.
    let closed = false;
    const stage = async () => { const real = await open(); return { ...real, close: () => { closed = true; return real.close(); } }; };
    await assert.rejects(openScene(stage, '', { do: () => { throw new Error('no such tile'); } }), /no such tile/);
    assert.ok(closed);
  });
});
