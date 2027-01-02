// What only a real window shows, in the installed Chrome with the built page: fingers, wheel, keys, frames without gaps, two pictures at once, and how long a
// key takes until it is on view. No server; everything ends with the command.   node src/areas/terminal/check.mjs   (VPC_DIST: a folder that is built already)
import { withBuild } from '../../../scripts/built.mjs';
import { focusField, misfits } from '../../../scripts/misfits.mjs';
import { stage } from '../../../scripts/stage.mjs';
import { CLAUDE, go, pc, scenes } from './scenes.mjs';
import { pixels, points } from './testing/pixels.mjs';

const DESK = { width: 1280, height: 800, scale: 1 };                 // an emulated density is not told right to WebGL
const TIGHT = [{ width: 360, height: 640, keyboard: true }, { width: 390, height: 844, keyboard: true }, { width: 360, height: 640, font: 130 }, { width: 640, height: 360 }];
let failed = 0;
const say = (good, what, more = '') => { if (!good) failed += 1; console.log(`${good ? 'ok  ' : 'FAIL'} ${what}${more && ` (${more})`}`); };
const show = (name) => scenes.find((scene) => scene.name === name).set;

/** Opens one terminal; `keys` gets what the page sends, as text, with the socket to answer on. */
async function open(dist, { size = DESK, shows = '', state, keys = () => {}, id = 't00000001' }) {
  const now = await stage({ ...show('shell'), door: 'web', size, dist, theme: 'dark' });        // on a light ground every point is lit
  const got = [];
  await pc(now.page, { shows, state, keys: (data, socket) => { got.push(data.toString('utf8')); keys(data.toString('utf8'), socket); } });
  await go(now.page, ['mercy', 'terminal', id]);
  await now.page.locator('.xterm-screen').waitFor();
  await now.page.waitForTimeout(500);
  return { ...now, got, typed: () => got.join('') };
}

const BOX = ['╭' + '─'.repeat(30) + '╮', ...Array.from({ length: 8 }, () => `│${' '.repeat(30)}│`), '╰' + '─'.repeat(30) + '╯'].join('\r\n');

/** A frame of box characters has to be one line: from the top to the bottom no row of pixels, and from left to right no column, may be empty. */
async function frames(dist) {
  for (const [name, size] of [['a computer', DESK], ['a phone', { width: 390, height: 844, touch: true, scale: 2 }], ['a phone, density 2.625', { width: 412, height: 915, touch: true, scale: 2.625 }]]) {
    const { page, close } = await open(dist, { size, shows: BOX });
    const { width, height, lit } = pixels(await page.locator('.xterm-screen').screenshot());
    const rows = Array.from({ length: height }, (_, y) => Array.from({ length: width }, (__, x) => lit(x, y)).filter(Boolean).length);
    const first = rows.findIndex(Boolean);
    const cell = await page.evaluate(() => { const s = document.querySelector('.xterm-screen').getBoundingClientRect(); return s.width; }) / width;
    const last = rows.findLastIndex((count, y) => count > 0 && y < first + 10 * 40 / cell && rows.slice(first, y).some(Boolean));
    const top = rows.reduce((best, count, y) => (y < first + 12 && count > rows[best] ? y : best), first);
    const bottom = rows.findLastIndex((count) => count > rows[top] * 0.9);
    const gaps = rows.slice(top, bottom).filter((count) => !count).length;
    const xs = Array.from({ length: width }, (_, x) => lit(x, top) || lit(x, top + 1) || lit(x, Math.max(0, top - 1)));
    const line = xs.slice(xs.indexOf(true), xs.lastIndexOf(true));
    say(last > first && bottom > top && gaps === 0 && !line.includes(false), `a frame has no gap on ${name}`, `${gaps} empty rows, ${line.filter((one) => !one).length} empty columns`);
    await close();
  }
}

async function fingers(dist) {
  const phone = { width: 390, height: 844, touch: true };
  const swipe = async (page, dy) => {
    const cdp = await page.context().newCDPSession(page);
    const at = (y, type) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x: 200, y }] });
    await at(300, 'touchStart');
    for (let step = 1; step <= 8; step += 1) await at(300 + (dy * step) / 8, 'touchMove');
    await at(0, 'touchEnd');
    await page.waitForTimeout(500);
  };
  const log = (page) => page.getByRole('log').count();

  let now = await open(dist, { size: phone, shows: 'mercy$ ' });
  await swipe(now.page, -120);
  say(!now.typed() && !await log(now.page), 'a swipe up at the prompt does nothing');
  await swipe(now.page, 160);
  say(await log(now.page) === 1 && !now.typed(), 'a swipe down at the prompt opens the history and types nothing', JSON.stringify(now.typed()));
  await now.close();

  now = await open(dist, { size: phone, shows: '\x1b[?1049h\x1b[?1000h\x1b[?1006h full screen', state: { alternate_on: true, mouse: true } });
  await swipe(now.page, 160);
  say(/\x1b\[<64;/.test(now.typed()) && !await log(now.page), 'a program with the mouse gets the swipe as a wheel');
  await now.page.touchscreen.tap(200, 300);
  await now.page.waitForTimeout(200);
  say(/\x1b\[<0;\d+;\d+M\x1b\[<0;\d+;\d+m/.test(now.typed()), 'and a tap as a click');
  await now.close();

  now = await open(dist, { size: phone, shows: '\x1b[?1049h less', state: { alternate_on: true } });
  await swipe(now.page, 160);
  say(/^(\x1b[[O]A)+/.test(now.typed()), 'a full-screen program without the mouse gets arrow keys');
  await now.close();

  now = await open(dist, { size: phone, shows: 'see src/app.ts:42:7 or https://vitest.dev/guide\r\nmercy$ ' });
  await now.page.touchscreen.tap(200, 400);
  say(await now.page.evaluate(() => document.activeElement?.tagName) === 'TEXTAREA', 'a tap puts the cursor into the field, so that the keyboard opens');
  await now.page.evaluate(() => document.activeElement.blur());
  await now.page.waitForTimeout(500);
  const { x, y } = await now.page.locator('.xterm-screen').boundingBox();
  await now.page.touchscreen.tap(x + 70, y + 8);
  await now.page.getByRole('dialog').waitFor();
  say(await now.page.getByRole('dialog').getByText('/home/mercy/CODE_FILES/face_detect/src/app.ts').count() === 1, 'a tap on a path shows the whole of it');
  await now.close();

  now = await open(dist, { size: phone, shows: 'mercy$ ' });
  const cdp = await now.page.context().newCDPSession(now.page);
  const two = (type, gap) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: gap ? [{ x: 200 - gap, y: 300, id: 1 }, { x: 200 + gap, y: 300, id: 2 }] : [] });
  await two('touchStart', 50); await two('touchMove', 70); await two('touchMove', 90); await two('touchEnd', 0);
  await now.page.waitForTimeout(400);
  const [usual, larger] = await now.page.evaluate(() => [16 * parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--term-size')), Number(localStorage.getItem('vpc-term:font'))]);
  say(usual > 0 && larger === Math.round(usual * 1.8) && !now.typed(), 'two fingers make the letters larger', `${usual} to ${larger}`);
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: 200, y: 300 }] });
  await now.page.waitForTimeout(800);
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await now.page.waitForTimeout(300);
  say(await log(now.page) === 1, 'a long press opens the history, whose text can be marked');
  await now.close();
}

async function computer(dist) {
  let now = await open(dist, { shows: 'mercy$ ' });
  const { page } = now;
  await page.keyboard.type('ls');
  for (const key of ['Escape', 'Tab', 'Shift+Tab', 'Shift+Enter', 'ArrowUp', 'Control+C', 'Control+R', 'Alt+b', 'Control+W', 'F5']) await page.keyboard.press(key);
  say(now.typed() === 'ls\x1b\t\x1b[Z\x1b\r\x1b[A\x03\x12\x1bb\x17\x1b[15~', 'every key reaches the PC', JSON.stringify(now.typed()));
  say(await page.evaluate(() => document.querySelector('.xterm-screen canvas:not(.xterm-link-layer)')?.getContext('webgl2') instanceof WebGL2RenderingContext), 'the graphics card draws');
  await page.mouse.move(700, 500);
  await page.mouse.wheel(0, 200);
  await page.waitForTimeout(150);
  const before = now.typed();
  await page.mouse.wheel(0, -200);
  await page.getByRole('log').waitFor();
  say(now.typed() === before, 'the wheel opens the history and types nothing');
  await page.waitForTimeout(300);
  await page.mouse.wheel(0, 400);
  await page.mouse.wheel(0, 400);
  await page.waitForTimeout(400);
  say(await page.getByRole('log').count() === 0, 'and at its end goes back to the terminal');
  await page.locator('.xterm-screen').click();
  await page.keyboard.press('Control+Shift+F');
  await page.getByLabel('Find in build').waitFor();
  await page.keyboard.type('error');
  await page.waitForTimeout(300);
  say(await page.locator('mark[data-now]').isVisible(), 'Ctrl Shift F finds, and what it found is on view');
  await page.keyboard.press('Escape');
  await now.close();

  now = await open(dist, { shows: CLAUDE });
  const count = points(await now.page.locator('.xterm-screen').screenshot());
  say(count > 900, 'the recorded screen of Claude Code is drawn', `${count} lit points`);
  await now.close();
}

/** After the lock nothing is left below the cover, also when it came while the page was still drawing. And Enter opens a new terminal: a browser decides that. */
async function sheets(dist) {
  const lines = Array.from({ length: 3000 }, (_, i) => `TOKEN-${i} ${'x'.repeat(90)}`).join('\r\n');
  const now = await open(dist, { shows: lines, keys: (_, socket) => socket.send(Buffer.from(lines)) });
  const { page, pcs } = now;
  const picture = () => page.locator('.xterm-screen').screenshot();
  const before = points(await picture());
  await page.locator('.xterm-screen').click();
  await page.keyboard.press('Enter');
  pcs.mercy.send({ t: 'locked', reason: 'idle' });
  await page.getByRole('dialog').getByRole('button', { name: 'Close' }).click();
  await page.getByRole('dialog').waitFor({ state: 'detached' });
  await page.evaluate(() => { document.querySelector('[role=application]').parentElement.parentElement.querySelectorAll(':scope > :not(:has([role=application]))').forEach((over) => { over.hidden = true; over.style.display = 'none'; }); });
  const after = points(await picture());
  say(before > 900 && after < 60, 'the lock leaves nothing of the picture', `${before} lit points before, ${after} after`);
  await now.close();

  const list = await stage({ ...show('shell'), door: 'web', size: DESK, dist });
  await go(list.page, ['mercy', 'terminal']);
  for (const name of [/^build/, /^tests/]) await list.page.getByRole('tab', { name }).click();      // the first of them stays in the page, hidden and in front of the second
  say(await list.page.locator('[role=application]:visible').evaluate((one) => one.getBoundingClientRect().bottom <= innerHeight), 'a tab further right shows its terminal');
  await list.page.getByRole('button', { name: 'New terminal' }).first().click();
  await list.page.getByLabel('Folder').fill('/etc');
  await list.page.getByLabel('Folder').press('Enter');
  await list.page.waitForTimeout(500);
  say(list.pcs.mercy.ran.some(({ act, args }) => act === 'term.new' && args.folder === '/etc'), 'Enter opens a new terminal in the folder that he wrote');
  await list.close();
}

/** From the key to the picture in the page itself; the PC here answers at once. */
async function quick(dist) {
  for (const [name, size] of [['computer', DESK], ['phone, 4 times slower', { width: 390, height: 844, touch: true }]]) {
    const { page, close } = await open(dist, { size, shows: 'mercy$ ', keys: (text, socket) => socket.send(Buffer.from(text)) });
    if (size.touch) await (await page.context().newCDPSession(page)).send('Emulation.setCPUThrottlingRate', { rate: 4 });
    if (size.touch) await page.getByRole('button', { name: 'Type key by key' }).click();
    else await page.locator('.xterm-screen').click();
    await page.evaluate(() => {
      window.took = [];
      let began = 0;
      document.addEventListener('keydown', () => { began = performance.now(); }, true);
      const watch = () => {
        // The letter is on view one frame after xterm has drawn it; a new row or a new canvas picture is not told, so each frame looks at the cursor.
        const at = document.querySelector('.xterm-helper-textarea')?.style.left;
        if (began && at !== window.last) { window.took.push(performance.now() - began); began = 0; }
        window.last = at;
        requestAnimationFrame(watch);
      };
      watch();
    });
    for (let i = 0; i < 40; i += 1) { await page.keyboard.type('abcdefghij'[i % 10]); await page.waitForTimeout(40); }
    const took = (await page.evaluate(() => window.took)).sort((a, b) => a - b);
    const median = took[took.length >> 1];
    say(took.length > 25 && median < 50, `from the key to the picture, ${name}`, `median ${median?.toFixed(1)} ms, worst ${took.at(-1)?.toFixed(1)} ms, ${took.length} keys`);
    await close();
  }
}

/** Every state of a phone again at its tightest sizes, straight from the state: fit.mjs passes the width of a tablet before, where another page stands. */
async function tight(dist) {
  let looks = 0;
  for (const scene of scenes.filter(({ set }) => !set.size || set.size === 'phone')) {
    for (const { width, height, font, keyboard } of TIGHT) {
      const now = await stage({ ...scene.set, dist, size: { width, height, touch: true, scale: 1 } });
      try {
        await scene.do(now);
        if (font) await now.page.evaluate((percent) => { document.documentElement.style.fontSize = `${percent}%`; }, font);
        const types = Boolean(keyboard) && await now.page.evaluate(focusField);           // without a field no keyboard opens
        if (types) await now.page.setViewportSize({ width, height: height - 300 });
        await now.page.waitForTimeout(Math.max(1000, scene.wait ?? 0));                   // a sheet is measured where it stays, not on its way up
        const found = await now.page.evaluate(misfits, types);
        looks += 1;
        if (found.length) say(false, `${scene.name} ${width}x${height}${font ? ` font ${font} %` : ''}${keyboard ? ' keyboard' : ''}`, found.join('; ').slice(0, 400));
      } catch (error) { say(false, `${scene.name} ${width}x${height}`, String(error).split('\n')[0]); }
      await now.close();
    }
  }
  say(true, `${looks} looks at the tightest sizes`);
}

/** A tablet that is turned, with a sheet open; and a change that waits for his answer while the phone's keyboard is open. */
async function turned(dist) {
  let now = await open(dist, { size: { width: 820, height: 1180, touch: true, scale: 1 }, shows: 'mercy$ ' });
  await now.page.getByRole('button', { name: 'More' }).first().click();
  await now.page.getByRole('dialog').getByRole('button', { name: 'Paste' }).click();
  await now.page.getByLabel('Text to paste').fill('npm ci\nnpm test');
  for (const [width, height] of [[1180, 820], [820, 1180], [1180, 820]]) { await now.page.setViewportSize({ width, height }); await now.page.waitForTimeout(300); }
  await now.page.getByRole('button', { name: 'Paste 2 lines' }).click();
  await now.page.getByRole('dialog').waitFor({ state: 'detached' });
  say(now.pcs.mercy.ran.some(({ act, args }) => act === 'term.paste' && args.text === 'npm ci\nnpm test'), 'a sheet and what he typed in it outlive three turns of a tablet');
  await now.close();

  now = await open(dist, { size: { width: 390, height: 844, touch: true, scale: 1 }, shows: 'mercy$ ' });
  await now.page.getByLabel('Command for build').tap();
  await now.page.setViewportSize({ width: 390, height: 500 });
  now.pcs.mercy.change({ id: 'c1', kind: 'rev', what: 'DNS of Home 5G', net: true, seconds_left: 47, state: 'pending', keep_act: 'change.keep_root' });
  await now.page.getByRole('button', { name: /Keep on/ }).click({ trial: true });
  const [field, keys, bar] = await Promise.all([now.page.getByLabel('Command for build'), now.page.getByRole('toolbar', { name: 'Keys' }), now.page.locator('[data-bars]')].map((one) => one.boundingBox()));
  say(field.y + field.height <= keys.y + 1 && keys.y + keys.height <= bar.y + 1, 'a change that waits stands below the line and the keys', `${[field, keys, bar].map(({ y, height }) => `${Math.round(y)}+${Math.round(height)}`)}`);
  await now.close();
}

const PARTS = { frames, fingers, computer, sheets, quick, turned, tight };
const wanted = process.argv.slice(2);
await withBuild(['terminal'], async (dist) => {
  for (const [name, part] of Object.entries(PARTS)) {
    if (wanted.length && !wanted.includes(name)) continue;
    try { await part(dist); } catch (error) { say(false, name, String(error).split('\n').slice(0, 3).join(' ')); }
  }
});
console.log(failed ? `${failed} failed` : 'all good');
process.exitCode = failed ? 1 : 0;
