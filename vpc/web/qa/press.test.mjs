// The engine of the presses on a planted app: a dead control and a control that no scene shows are found, a real one is not.
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { readdirSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { promisify } from 'node:util';
import { WEB } from './list.mjs';
import { exemptFaults, faultsOf, missingOf } from './runtime/judge.mjs';
import { part } from './runtime/parts.mjs';
import { withPlanted } from './runtime/planted-run.mjs';
import { controlCells } from './runtime/shoot.mjs';

test('a press that neither shows nor sends anything is dead, and what no scene shows is missed', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ work, sites, run }) => {
    const { presses, done } = await run();
    const dead = new Set(presses.filter((one) => one.dead).map((one) => one.label));
    assert.deepEqual([...dead], ['Nothing']);
    assert.ok(presses.some((one) => one.label === 'Save' && one.how === 'click' && !one.faults.length), JSON.stringify(presses.filter((one) => one.label === 'Save')));
    assert.ok(presses.some((one) => one.label === 'By hand' && !one.dead));
    assert.deepEqual(presses.filter((one) => one.label === 'Load again').flatMap((one) => one.faults), []);
    const items = sites.map((site) => ({ ...site, kind: 'control' }));
    const missing = missingOf(items, { ...done, states: new Set() });
    assert.deepEqual(missing, ['src/main.tsx#App/button.onClick[3]'],'the control that no scene shows, and only that: the listener and the handler set by hand ran');
    assert.ok(readdirSync(join(work, 'shots')).some((file) => file.endsWith('-after.png')));
  });
});

test('a scene that is kept on the phone is not pressed on a computer, where its own buttons are not there', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run }) => {
    const { presses } = await run({ scenes: [{ name: 'one', set: { size: 'phone' } }], sizes: ['phone', 'desk'] });
    assert.deepEqual([...new Set(presses.map((one) => one.size))], ['phone']);
  });
});

/** A chosen radio, a button that keeps the focus elsewhere and opens a sheet, and a second sheet that takes the first one's place. */
const SHEETS = `<!doctype html><button role="radio" aria-checked="true">My computer</button> <button id="kept">Keys</button> <button id="held">Tools</button> <button aria-current="page">Home</button>
<dialog id="one"><button id="next">Next</button></dialog><dialog id="two"><button id="last">Do it</button></dialog><script>
  const [one, two] = [document.getElementById('one'), document.getElementById('two')];
  document.getElementById('kept').addEventListener('pointerdown', (event) => event.preventDefault());
  document.getElementById('kept').addEventListener('click', () => one.showModal());
  // The other way to keep it: the pointer goes down, only the mouse's default is held back.
  document.getElementById('held').addEventListener('mousedown', (event) => event.preventDefault());
  document.getElementById('held').addEventListener('click', () => one.showModal());
  document.getElementById('next').addEventListener('click', () => { one.close(); two.showModal(); });
  document.getElementById('last').addEventListener('click', (event) => { event.target.textContent = 'Done'; });
  // The marks that the build of the check gives each element, so that these count as controls of the area.
  document.querySelectorAll('button').forEach((button) => window.__qa.made.set(button, 'src/main.tsx:1:1'));
</script>`;

test('a chosen radio is not dead, a sheet in the place of a sheet is new, and a control that keeps the focus elsewhere is owed none', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    const { presses } = await run({ open: async () => { const shown = await open(); await shown.page.setContent(SHEETS); return shown; } });
    assert.deepEqual(presses.filter((one) => ['My computer', 'Home'].includes(one.label) && one.dead), []);
    assert.deepEqual(presses.filter((one) => one.faults.some((fault) => fault.startsWith('the focus does not come back'))).map((one) => `${one.label} ${one.how}`), []);
    assert.ok(presses.some((one) => one.label === 'Do it'), 'the button of the second sheet was pressed');
  });
});

test('a run that is cut after each scene presses what one run presses, and nothing twice', { timeout: 180_000 }, async () => {
  await withPlanted(async ({ work, run }) => {
    const scenes = [{ name: 'one' }, { name: 'two' }];
    const whole = await run({ scenes });
    const saved = part(join(work, 'press.part.json'), 'as it was');
    let left = [];
    let result;
    for (let command = 0; command < 4 && left.at(-1) !== 0; command += 1) {
      result = await run({ scenes, due: () => true, keep: saved.keep, kept: part(join(work, 'press.part.json'), 'as it was').kept });
      left.push(result.left);
    }
    assert.deepEqual(left, [1, 0], 'one scene to a command');
    const told = (found) => found.presses.map((one) => `${one.scene} ${one.label} ${one.how} ${one.faults.length}`);
    assert.deepEqual(told(result), told(whole));
    assert.deepEqual([...result.done.ran].sort(), [...whole.done.ran].sort());
    assert.equal(part(join(work, 'press.part.json'), 'the code was changed').kept, undefined, 'a part of other code is not gone on with');
  });
});

/** A sheet with a button that changes the PC: what it sends brings the answers of a PC that refuses, is busy or gone. */
const DEEP = `<!doctype html><button>Keys</button> <button>Idle</button><dialog><button>Lock</button></dialog><script>
  const [keys, idle, lock] = document.querySelectorAll('button');  keys.onclick = () => document.querySelector('dialog').showModal(); lock.onclick = () => window.qaSend();
  [keys, idle, lock].forEach((button, i) => window.__qa.made.set(button, 'src/main.tsx:' + (i + 1) + ':1'));
</script>`;

test('a long scene is cut behind a press, and the commands together press what one run presses', { timeout: 180_000 }, async () => {
  await withPlanted(async ({ work, run, open }) => {
    const opened = async () => {
      const shown = await open();
      const fake = { pc: { name: 'here' }, ran: [], options: { acts: {} }, drop: async () => {} };
      await shown.page.exposeFunction('qaSend', () => { fake.ran.push({ act: 'power.lock', args: {} }); });      await shown.page.setContent(DEEP);
      return { ...shown, pcs: { here: fake } };
    };
    const scenes = [{ name: 'one' }, { name: 'two', again: true }];
    const whole = await run({ scenes, open: opened });
    const told = (found) => found.presses.map((one) => `${one.scene} ${one.place} ${one.label} ${one.how} ${one.faults.length}`);
    for (const time of [{ due: () => true }, { overdue: () => true }]) {
      let [result, commands, saved] = [null, 0, () => part(join(work, `${Object.keys(time)}.part.json`), 'as it was')];
      do { result = await run({ scenes, open: opened, ...time, keep: saved().keep, kept: saved().kept }); commands += 1; } while (result.left && commands < 100);
      assert.deepEqual(told(result), told(whole));
      assert.deepEqual([...result.done.answers].sort(), [...whole.done.answers].sort());
      assert.ok(commands >= 5, `${commands} commands: not cut with ${Object.keys(time)} (due: a scene with "again", overdue: any other)`);
    }
  });
});

test('a listener that only a step reaches has the two pictures of the step', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ work, run }) => {
    const place = 'src/main.tsx#App/window.on:keydown[0]';
    const step = Object.assign((page) => page.keyboard.press('?'), { scene: 'two' });
    const scenes = [{ name: 'one', still: true }, { name: 'two', still: true }];
    const { presses } = await run({ scenes, steps: { [place]: step } });
    assert.deepEqual(presses.map((one) => [one.place, one.scene, one.how, one.faults]), [[place, 'two', 'step', []]]);
    assert.ok([presses[0].before, presses[0].after].every((file) => readdirSync(join(work, 'shots')).includes(file)));
    const [cell] = controlCells(presses, join(work, 'shots'));
    assert.ok(cell.covers.includes(place));
  });
});

test('a line of the shortcut list or of a page outside the build counts by its step, a key that runs nothing does not', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ sites, run }) => {
    const line = (name, type, file) => ({ place: `${file}#${name}`, type, at: `${file}:${name}`, file });
    const [help, idle] = [line('shortcuts/help', 'shortcut', 'src/main.tsx'), line('shortcuts/idle', 'shortcut', 'src/main.tsx')];
    const plain = line('plain/a[0]', 'link', 'public/offline.html');
    const step = (key) => Object.assign((page) => (key ? page.keyboard.press(key) : undefined), { scene: 'one' });
    const steps = { [help.place]: step('?'), [idle.place]: step(null), [plain.place]: step(null) };
    const { done } = await run({ sites: [...sites, help, idle, plain], scenes: [{ name: 'one', still: true }], steps });
    assert.deepEqual([help, idle, plain].map((one) => done.ever.has(one.place)), [true, false, true]);
  });
});

/**
 * A box round a button that only keeps the cursor where it is, a box that acts by itself without ever taking the focus, a field
 * that only shows a text and a switch that is gone once it is on, as React marks them.
 */
const BOXES = `<!doctype html><div id="pad" aria-label="pad" style="width:90px;height:60px"><button>1</button></div>
<div id="card" aria-label="card" style="width:90px;height:40px">card</div>
<textarea readonly aria-label="shown">text</textarea> <button role="switch" aria-checked="false" id="once">once</button>
<button role="switch" aria-checked="false" id="asks">asks</button><dialog id="sure"><button>Sure</button></dialog><button id="first">Yes</button><script>
  // Each its own place in the code: Enter and Space are tried once for one piece of code.
  const mark = (id, name, at) => {
    const props = { [name]: Object.assign(() => {}, { __qa: [at] }) };
    document.getElementById(id).__reactProps$qa = props;
    window.__qa.made.set(props, at);
  };
  mark('pad', 'onPointerDown', 'src/main.tsx:1:1');
  mark('card', 'onPointerDown', 'src/main.tsx:2:1');
  document.querySelectorAll('textarea, #once, #asks, #first').forEach((one) => window.__qa.made.set(one, 'src/main.tsx:1:1'));
  document.getElementById('first').addEventListener('click', (event) => { event.target.textContent = 'Said'; });
  document.getElementById('first').focus();          // as the first button of Telegram's popup, which has the focus already
  document.getElementById('once').addEventListener('click', (event) => event.target.remove());
  document.getElementById('asks').addEventListener('click', () => document.getElementById('sure').showModal());
</script>`;

test('a keeper of the cursor, a field to read and a switch that goes get only what can be done with them', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    const { presses } = await run({ sizes: ['phone', 'desk'], open: async () => { const shown = await open(); await shown.page.setContent(BOXES); return shown; } });
    const ways = (label) => [...new Set(presses.filter((one) => one.label === label).map((one) => one.how))].sort();
    assert.deepEqual([ways('pad'), ways('card'), ways('shown')], [['click', 'tap'], ['click', 'enter', 'space', 'tap'], ['long', 'paste']]);
    assert.deepEqual(presses.filter((one) => ['once', 'asks'].includes(one.label) && one.faults.some((fault) => fault.startsWith('cannot be pressed'))), []);
    assert.deepEqual(presses.filter((one) => one.label === 'Yes' && one.faults.some((fault) => fault === 'the focus of the keyboard is not seen')), []);
  });
});

test('a button of a question that is drawn outside the page counts for the control that asked', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    // As Telegram's own popup: drawn by nobody of the app, with no handler of its own.
    const asking = async () => {
      const shown = await open();
      await shown.page.evaluate(() => [...document.querySelectorAll('button')].find((one) => one.textContent === 'Save').addEventListener('click', () => {
        const dialog = document.body.appendChild(document.createElement('dialog'));
        const yes = dialog.appendChild(Object.assign(document.createElement('button'), { textContent: 'Yes', onclick: () => dialog.close() }));
        dialog.showModal();
        yes.focus();
      }));
      return shown;
    };
    const { presses } = await run({ open: asking });
    const answers = presses.filter((one) => one.label === 'Yes');
    assert.ok(answers.length, 'the question was answered');
    assert.deepEqual([...new Set(answers.map((one) => one.place))], ['src/main.tsx#App/button.onClick[0]']);
  });
});

test('what can come back is asked for only where something changes a PC', () => {
  const items = [{ place: 'answer:busy', kind: 'answer' }];
  const done = (sent) => ({ seen: new Set(), states: new Set(), answers: new Set(), sent });
  assert.deepEqual(missingOf(items, done([{ id: 'settings.list', changes: false }])), []);
  assert.deepEqual(missingOf(items, done([{ id: 'power.lock', changes: true }])), ['answer:busy']);
});

test('a press is wrong when it sends another action, another PC or other arguments, or nothing', () => {
  const sent = [{ pc: 'here', id: 'power.lock', args: {} }];
  const base = { how: 'click', sent, ran: ['k'], changed: true, off: false, kind: 'button', place: 'p', console: [], faults: [] };
  assert.deepEqual(faultsOf(base, { p: sent }).faults, []);
  for (const other of [{ pc: 'there', id: 'power.lock', args: {} }, { pc: 'here', id: 'power.restart', args: {} }, { pc: 'here', id: 'power.lock', args: { now: true } }]) {
    assert.equal(faultsOf(base, { p: [other] }).faults.length, 1, JSON.stringify(other));
  }
  assert.match(faultsOf({ ...base, sent: [] }, { p: sent }).faults[0], /does not send/);
  // one piece of code that serves several rows: `null` says that some of them send nothing, and a wrong send stays wrong
  assert.deepEqual(faultsOf({ ...base, sent: [] }, { p: [null, ...sent] }).faults, []);
  assert.equal(faultsOf(base, { p: [null] }).faults.length, 1);
  assert.equal(faultsOf({ ...base, sent: [], changed: false, ran: [] }).dead, true);
  assert.match(faultsOf({ ...base, how: 'early' }, { p: sent }).faults[0], /let go early/);
  assert.match(faultsOf({ ...base, sent: [], console: ['TypeError'] }).faults[0], /console/);
  // `*` takes any value of that argument that is there, and nothing else.
  const forgot = (args) => faultsOf({ ...base, sent: [{ pc: 'here', id: 'devices.forget', args }] }, { p: [{ pc: 'here', id: 'devices.forget', args: { id: '*' } }] }).faults.length;
  assert.deepEqual([forgot({ id: 'a1' }), forgot({ id: 'a1', all: true }), forgot({})], [0, 1, 1]);
});

test('a scene that says `again` presses what an earlier one has pressed', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run }) => {
    const { presses } = await run({ scenes: [{ name: 'one' }, { name: 'two', again: true }] });
    const clicks = (name) => presses.filter((one) => one.scene === name && one.how === 'click').length;
    assert.equal(clicks('two'), clicks('one'));
  });
});

test('a button that loads the page anew is read when the new page has run its script, not before', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run, open }) => {
    // The new page arrives at once and its script a second later: in between nothing can tell what ran.
    const slow = async () => {
      const shown = await open();
      await shown.page.route('**/*.js', async (route) => { await new Promise((done) => setTimeout(done, 1000)); await route.fallback(); });
      return shown;
    };
    const { presses } = await run({ open: slow });
    assert.deepEqual(presses.filter((one) => one.label === 'Load again').flatMap((one) => one.faults), []);
  });
});

test('a browser that is gone ends the run, and its scenes are not written down as faults of the page', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ run }) => {
    const failing = (message) => async () => { throw new Error(message); };
    await assert.rejects(run({ open: failing('browser.newContext: Target page, context or browser has been closed') }), /has been closed/);
    const { presses } = await run({ open: failing('no such page') });
    assert.match(presses[0].faults[0], /^the scene cannot be run: no such page$/);
  });
});

test('at most 3 places in 100 are exempt, each with a reason', () => {
  const items = Array.from({ length: 100 }, (_, i) => ({ place: `p${i}` }));
  assert.deepEqual(exemptFaults(items, { p1: 'only on a PC with a fingerprint reader' }), { count: 1, faults: [] });
  assert.equal(exemptFaults(items, { p1: ' ' }).faults.length, 1);
  assert.equal(exemptFaults(items, { p1: 'a', p2: 'b', p3: 'c', p4: 'd' }).faults.length, 1);
  assert.equal(exemptFaults(items, { gone: 'x' }).faults.length, 1);
});

test('node qa/press.mjs without an area says how it is used', async () => {
  await assert.rejects(promisify(execFile)(process.execPath, [join(WEB, 'qa/press.mjs')]), /node qa\/press\.mjs <area>/);
});
