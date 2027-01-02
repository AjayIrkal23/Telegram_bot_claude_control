// What the tool once said of a page that was right. Beside each stands the same thing gone wrong, which it still finds.
//   node --test qa/kinds.test.mjs
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { targets } from './kinds.mjs';
import { marked, showing, withPlanted } from './runtime/planted-run.mjs';
import { openScene } from './world.mjs';

const slow = { timeout: 180_000 };
const faultsAt = (presses, words) => [...new Set(presses.filter((one) => one.faults.some((fault) => fault.startsWith(words))).map((one) => `${one.label} ${one.how}`))].sort();
const deadAt = (presses, how) => [...new Set(presses.filter((one) => one.dead && one.how === how).map((one) => one.label))].sort();
const pressed = async (run, open, html, sizes = ['desk']) => (await run({ sizes, open: () => showing(open, html) })).presses;

// A divider goes one step for each of the four arrows: after all of them it stands where it began.
const EDGES = marked(`<div id="moves" data-at="0" role="separator" tabindex="0" aria-label="moves" style="width:10px;height:90px"></div>
  <div id="stuck" role="separator" tabindex="0" aria-label="stuck" style="width:10px;height:90px"></div>`, `
  let at = 0;
  mark('moves', ['onKeyDown'], 'src/x.tsx:1:1').addEventListener('keydown', (event) => {
    at += { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[event.key] ?? 0;
    event.target.dataset.at = at;
  });
  mark('stuck', ['onKeyDown'], 'src/x.tsx:2:1');`);

test('a divider that the arrows move there and back is not dead, one that they do not move is', slow, async () => {
  await withPlanted(async ({ run, open }) => {
    assert.deepEqual(deadAt(await pressed(run, open, EDGES), 'arrows'), ['stuck']);
  });
});

// A terminal takes the keyboard back when its sheet closes; another button's sheet leaves it nowhere. A row of a tree cannot be
// focused: the box around it had the keyboard, and has it again.
const SHEETS = marked(`<button id="keys">Commands</button> <button id="lost">Lost</button>
  <div class="xterm"><textarea aria-label="term" readonly></textarea></div>
  <div role="tree" tabindex="0" aria-label="files"><div id="row" role="treeitem">docs</div></div>
  <dialog id="sheet"><button id="done">Done</button></dialog>`, `
  const sheet = document.getElementById('sheet');
  const opens = (after) => () => { sheet.onclose = () => setTimeout(after); sheet.showModal(); };
  mark('keys', ['onClick'], 'src/x.tsx:1:1').addEventListener('click', opens(() => document.querySelector('textarea').focus()));
  mark('lost', ['onClick'], 'src/x.tsx:2:1').addEventListener('click', opens(() => document.activeElement.blur()));
  mark('row', ['onContextMenu'], 'src/x.tsx:3:1').addEventListener('contextmenu', (event) => { event.preventDefault(); opens(() => {})(); });
  mark('done', ['onClick'], 'src/x.tsx:4:1').addEventListener('click', () => sheet.close());`);

test('a terminal that holds the focus, and the list around a row, have it back; nowhere is not back', slow, async () => {
  await withPlanted(async ({ run, open }) => {
    const presses = await pressed(run, open, SHEETS);
    assert.deepEqual(faultsAt(presses, 'the focus does not come back'), ['Lost click', 'Lost enter', 'Lost space']);
    assert.ok(presses.some((one) => one.label === 'docs' && one.how === 'right'), 'the row was pressed with the right button');
  });
});

/** A list that keeps the keyboard itself, as the file tree: `shows` marks the row where the arrows stand. */
const list = (shows) => marked(`<style>[role=option] { height: 30px } ${shows ? '#list:focus-visible [data-now] { background: #000 }' : ''}</style>
  <div id="list" role="listbox" tabindex="0" aria-label="found"><div id="r0" role="option">one</div><div id="r1" role="option"><div id="menu">two</div></div><div id="r2" role="option">idle</div></div><p id="said"></p>`, `
  // What a row shows may take the right button for itself: the keys reach the row, never this box.
  mark('menu', ['onContextMenu'], 'src/x.tsx:7:1').addEventListener('contextmenu', (event) => { event.preventDefault(); document.getElementById('said').textContent = 'menu'; });
  const box = document.getElementById('list');
  let now = 0;
  const draw = () => { box.setAttribute('aria-activedescendant', 'r' + now); [...box.children].forEach((row, i) => row.toggleAttribute('data-now', i === now)); };
  const open = (i) => { if (i < 2) document.getElementById('said').textContent = 'opened ' + i; };
  draw();
  mark('list', ['onKeyDown', 'onScroll'], 'src/x.tsx:9:1').addEventListener('keydown', (event) => {
    now = Math.max(0, Math.min(2, now + ({ ArrowDown: 1, ArrowUp: -1 }[event.key] ?? 0)));
    draw();
    if (event.key === 'Enter' || event.key === ' ') open(now);
  });
  for (const i of [0, 1, 2]) mark('r' + i, ['onClick'], 'src/x.tsx:' + (i + 1) + ':1').addEventListener('click', () => open(i));`);

test('a row of a list that keeps the keyboard is reached with its arrows: Enter opens it, and its mark is looked for', slow, async () => {
  await withPlanted(async ({ run, open }) => {
    const good = await pressed(run, open, list(true));
    assert.deepEqual(faultsAt(good, 'the focus of the keyboard'), []);
    assert.ok(good.some((one) => one.label === 'two' && one.how === 'enter' && !one.dead && one.text.includes('opened 1')), 'Enter reached the second row');
    assert.deepEqual(deadAt(good, 'enter'), ['idle'], 'a row that Enter does nothing with is still dead');
    assert.deepEqual([...new Set(good.filter((one) => one.label === 'found').map((one) => one.how))], ['arrows'], 'the list itself takes the arrows');
    assert.deepEqual(faultsAt(await pressed(run, open, list(false)), 'the focus of the keyboard'), ['idle enter', 'one enter', 'two enter']);
  });
});

// What only takes a drop, a form, what only keeps the cursor, what is open already and a row of tabs with one: nothing to do for a press.
const RESTS = marked(`<div id="drop" style="width:90px;height:30px">drop</div> <div id="both" style="width:90px;height:30px">both</div>
  <form id="ask" aria-label="question"><p>Nothing brings it back</p><button type="button">Delete</button></form>
  <div id="head" aria-label="head" style="width:300px;height:40px"><button>Save</button></div> <div id="alone" aria-label="alone" style="width:90px;height:30px">alone</div>
  <div role="tree"><div id="here" role="treeitem" aria-selected="true">app.ts</div><div id="there" role="treeitem" aria-selected="false">other.ts</div></div>
  <div id="one" role="tablist" aria-label="one tab"><button role="tab" aria-selected="true">bash</button></div>
  <div id="two" role="tablist" aria-label="two tabs"><button role="tab" aria-selected="true">zsh</button><button role="tab">fish</button></div>`, `
  const at = (id, names, line) => mark(id, names, 'src/x.tsx:' + line + ':1');
  at('drop', ['onDrop'], 1); at('both', ['onDrop', 'onClick'], 2); at('head', ['onMouseDown'], 3); at('alone', ['onMouseDown'], 4);
  at('here', ['onClick'], 5); at('there', ['onClick'], 6); at('one', ['onKeyDown'], 7); at('two', ['onKeyDown'], 8); at('ask', ['onSubmit'], 9);`);

test('a drop target and a form are not pressed; a keeper of the cursor, the open row and one tab owe nothing, their neighbours do', slow, async () => {
  await withPlanted(async ({ run, open }) => {
    const shown = await showing(open, RESTS);
    const labels = (await targets(shown.page)).map((one) => one.label);
    assert.ok(labels.includes('both') && labels.includes('Delete') && !labels.includes('drop') && !labels.includes('question'), String(labels));
    await shown.close();
    const presses = await pressed(run, open, RESTS);
    assert.deepEqual(deadAt(presses, 'click'), ['Delete', 'Save', 'alone', 'both', 'fish', 'other.ts']);
    assert.deepEqual(deadAt(presses, 'arrows'), ['two tabs']);
  });
});

// A row of a list watches the finger for its long press; a handle that only watches it is dragged.
const HELD = marked(`<button id="row">report.pdf</button> <div id="handle" style="width:90px;height:30px">handle</div>`, `
  mark('row', ['onPointerDown', 'onPointerMove', 'onContextMenu', 'onClick'], 'src/x.tsx:1:1');
  mark('handle', ['onPointerDown', 'onPointerMove'], 'src/x.tsx:2:1');`);

test('a row with a long press is clicked and typed on, not dragged; a handle is dragged', slow, async () => {
  await withPlanted(async ({ run, open }) => {
    const presses = await pressed(run, open, HELD);
    for (const how of ['click', 'enter', 'space', 'right']) assert.deepEqual(deadAt(presses, how), ['report.pdf'], how);
    assert.deepEqual(deadAt(presses, 'drag'), ['handle']);
  });
});

// Two switches that only the page knows of: a finger turns one and turns it back, the other does nothing.
const SWITCHES = marked(`<button id="mark" role="switch" aria-checked="false">mark</button> <button id="stuck" role="switch" aria-checked="false">stuck</button>
  <style>[aria-checked="true"] { background: black; color: white; }</style>`, `
  mark('mark', ['onClick'], 'src/x.tsx:1:1'); mark('stuck', ['onClick'], 'src/x.tsx:2:1');
  document.getElementById('mark').onclick = (event) => event.target.setAttribute('aria-checked', event.target.getAttribute('aria-checked') !== 'true');`);

test('a switch that is on after the first tap and off after the second is not dead, one that stays is', slow, async () => {
  await withPlanted(async ({ run, open }) => {
    const presses = await pressed(run, open, SWITCHES, ['phone']);
    assert.deepEqual(deadAt(presses, 'back'), ['stuck']);
    assert.deepEqual(deadAt(presses, 'tap'), ['stuck']);
  });
});

// A button that sends an action and shows what the PC answers: the tool then makes the PC refuse it.
const ANSWERS = `<!doctype html><button>Lock</button> <p></p><script>
  const lock = document.querySelector('button');
  lock.onclick = () => window.qaSend().then((msg) => { document.querySelector('p').textContent = msg; });
  window.__qa.made.set(lock, 'src/x.tsx:1:1');
</script>`;

test('a refusal that the tool makes up speaks the words of the app, not the code', slow, async () => {
  await withPlanted(async ({ run, open }) => {
    const fake = { pc: { name: 'here' }, ran: [], options: { acts: {} }, drop: async () => {} };
    const answers = async () => {
      const shown = await open();
      await shown.page.exposeFunction('qaSend', () => { try { fake.options.acts['power.lock']?.(); } catch (refused) { return refused.msg; } fake.ran.push({ act: 'power.lock', args: {} }); return 'locked'; });
      await shown.page.setContent(ANSWERS);
      return { ...shown, pcs: { here: fake } };
    };
    const { presses } = await run({ open: answers });
    const drawn = (mode) => presses.find((one) => one.place === `answer:${mode}`).text;
    assert.match(drawn('refused'), /Only somebody at here could undo this\./);
    assert.match(drawn('busy'), /Something else was running\./);
    assert.match(drawn('need_phone'), /Not confirmed on the phone yet\./);
    assert.doesNotMatch(presses.map((one) => one.text).join(), /says:/);
  });
});

test('one computer size is drawn at a pixel density of 1, where a terminal is drawn by the graphics card', slow, async () => {
  await withPlanted(async ({ open }) => {
    const seen = [];
    const stage = (set) => { seen.push(set.size); return open(); };
    for (const size of ['phone', 'desk', { width: 1024, height: 768 }, { width: 1920, height: 1080 }, { width: 768, height: 1024, touch: true }]) {
      (await openScene(stage, '', {}, { size })).close();
    }
    assert.deepEqual(seen, ['phone', 'desk', { width: 1024, height: 768, scale: 1 }, { width: 1920, height: 1080 }, { width: 768, height: 1024, touch: true }]);
  });
});
