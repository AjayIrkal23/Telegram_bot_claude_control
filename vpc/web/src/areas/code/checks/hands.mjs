// What fingers and the keyboard of a phone do in the editor (check.mjs).
import { AT } from '../testing/project.ts';
import { button, compose, DESK, open, PHONE, say, tapEnd } from './window.mjs';

export async function keyboard(dist) {
  const { page, cdp, save, close, problems } = await open(dist, { text: 'function a() {\n  \n}\n' });
  const marks = await page.locator('.cm-content').evaluate((el) => ['autocorrect', 'autocapitalize', 'spellcheck'].map((name) => el.getAttribute(name)));
  say(String(marks) === 'off,off,false', 'autocorrection and capitals are off', String(marks));
  say(await page.evaluate(() => 'EditContext' in window && Boolean(document.querySelector('.cm-content').editContext)), 'the keyboard speaks with the editor itself, not with the page');
  await tapEnd(page, 1);
  await compose(cdp, 'const', ' ');
  await compose(cdp, 'größe', ' ');
  await cdp.send('Input.insertText', { text: '=' });
  await cdp.send('Input.insertText', { text: ' ' });
  for (const sign of ['[', '(', '"']) await button(page, sign).click();
  await compose(cdp, 'schön');
  for (const sign of ['"', ')', ']']) await button(page, sign).click();
  await button(page, ';').click();
  await page.keyboard.press('Enter');
  await compose(cdp, 'return');
  await button(page, 'Undo').click();
  await button(page, 'Redo').click();
  const written = await save();
  say(written === 'function a() {\n  const größe = [("schön")];\n  return\n}\n', 'letters, words under construction, brackets from the row and a new line arrive as typed', JSON.stringify(written));
  await compose(cdp, 'x');
  await cdp.send('Input.insertText', { text: 'y' });
  await page.keyboard.press('Backspace');
  const less = await save();
  say(less.endsWith('\n  returnx\n}\n'), 'and what the keyboard takes back is gone', JSON.stringify(less.slice(-20)));
  say(problems.length === 0, 'nothing breaks the content policy', problems.slice(0, 3).join(' | '));
  await close();
}

/** Without a pause, as fast as a page can be told: no letter and no line break may get lost, whatever the phone is busy with (editor/enter.ts). */
export async function quick(dist) {
  for (const [name, rate] of [['a phone', 1], ['a phone, 6 times slower', 6]]) {
    const { page, cdp, save, close } = await open(dist, { text: '' });
    await tapEnd(page, 0);
    await cdp.send('Emulation.setCPUThrottlingRate', { rate });
    let wanted = '';
    for (let i = 0; i < 25; i += 1) { await compose(cdp, `wort${i}`); await page.keyboard.press('Enter'); wanted += `wort${i}\n`; }
    for (const sign of 'if a > 1 return; // done\n'.repeat(4)) { await (sign === '\n' ? page.keyboard.press('Enter') : cdp.send('Input.insertText', { text: sign })); wanted += sign; }
    const got = await save();
    say(got === wanted, `everything arrives, however fast he types, on ${name}`, got === wanted ? `${wanted.length} signs` : JSON.stringify(got.slice(0, 200)));
    await close();
  }
}

export async function oddEnds(dist) {
  for (const [name, text, size, wanted] of [
    ['a phone', 'one\r\ntwo\nthree\r\n', PHONE, ['Yone\rX\ntwo\nthree\r\n', 'YoneX\r\ntwo\nthree\r\n']], ['a computer', '\ufeffone\r\ntwo\r\n', DESK, ['\ufeffYoneX\r\ntwo\r\n']],
  ]) {
    const { page, cdp, save, close } = await open(dist, { text, size });
    const put = (sign) => (size.touch ? compose(cdp, sign) : page.keyboard.type(sign));
    if (size.touch) await tapEnd(page, 0); else { await page.locator('.cm-line').first().click(); await page.keyboard.press('End'); }
    await put('X');
    await page.keyboard.press('Control+Home');
    await put('Y');
    const got = await save();
    say(wanted.includes(got), `line ends of every kind stay, on ${name}`, JSON.stringify(got));
    await close();
  }
}

export async function finger(dist) {
  const { page, cdp, close } = await open(dist);
  const box = await page.locator('.cm-line').nth(1).boundingBox();
  // Chrome on a computer does not mark a word under a resting finger, not even in plain text. So: nothing of ours is in the way of it, and what the handles of the
  // system mark (they move the selection of the page) is what the editor works with.
  const held = await page.evaluate(({ x, y }) => {
    const [el, stopped] = [document.elementFromPoint(x, y), []];
    for (const type of ['contextmenu', 'selectstart']) { const event = new Event(type, { bubbles: true, cancelable: true }); el.dispatchEvent(event); if (event.defaultPrevented) stopped.push(type); }
    for (let up = el; up; up = up.parentElement) { const { userSelect, touchAction } = getComputedStyle(up); if (userSelect === 'none' || touchAction === 'none') stopped.push(`${up.className} ${userSelect} ${touchAction}`); }
    return stopped;
  }, { x: box.x + 60, y: box.y + 9 });
  say(!held.length && await page.locator('.cm-selectionLayer').count() === 0, 'a finger marks with the handles of the system: nothing holds them up, and the editor draws none of its own on Android', held.join(', '));
  await page.touchscreen.tap(box.x + 60, box.y + 9);
  await page.evaluate(() => {
    const [from, to] = [1, 3].map((line) => document.createTreeWalker(document.querySelectorAll('.cm-line')[line], NodeFilter.SHOW_TEXT).nextNode());
    getSelection().setBaseAndExtent(from, 0, to, 3);
  });
  await page.waitForTimeout(400);
  await cdp.send('Input.insertText', { text: 'Z' });
  const got = await page.locator('.cm-line').nth(1).textContent();
  say(got.startsWith('Z How long'), 'and what he marked over three lines is replaced by what he types', JSON.stringify(got.slice(0, 30)));
  const two = (type, gap) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: gap ? [{ x: 195 - gap, y: 400, id: 1 }, { x: 195 + gap, y: 400, id: 2 }] : [] });
  const size = () => page.locator('.cm-editor').evaluate((el) => getComputedStyle(el).fontSize);
  const before = await size();
  await two('touchStart', 50); await two('touchMove', 70); await two('touchMove', 90); await two('touchEnd', 0);
  await page.waitForTimeout(300);
  say(parseFloat(await size()) > parseFloat(before) && await page.evaluate(() => visualViewport.scale) === 1, 'two fingers make the letters larger, not the page', `${before} to ${await size()}`);
  await close();
}

/** A tap on a line of what changed goes to that line of the file. */
export async function changed(dist) {
  const { page, close } = await open(dist);
  await button(page, 'app.ts: files, search and changes').click();
  await page.getByRole('tab', { name: /^Changes/ }).click();
  await page.getByRole('option', { name: /app\.ts/ }).first().click();
  const line = page.locator('.cm-line', { hasText: 'if (next === state) continue;' });
  await line.waitFor();
  await page.waitForTimeout(400);
  const box = await line.boundingBox();
  await page.touchscreen.tap(box.x + 60, box.y + 9);
  await page.getByRole('region', { name: /^What changed/ }).waitFor({ state: 'detached' });
  await page.waitForTimeout(400);
  const now = await page.locator('.cm-activeLine').first().textContent();
  say(now.includes('if (next === state) continue;'), 'a tap on a changed line opens the file at that line', now.trim());
  await close();
}

/** With the keyboard open: header, text and signs stand above it, and a tap on a button of the page is not lost when the keyboard goes. */
export async function above(dist) {
  const { page, cdp, disk, close } = await open(dist);
  await tapEnd(page, 1);
  await compose(cdp, 'x');
  await page.setViewportSize({ width: 390, height: 500 });
  await page.waitForTimeout(400);
  const [head, line, row] = await Promise.all([button(page, 'Save'), page.locator('.cm-activeLine'), page.getByRole('toolbar', { name: 'Signs' })].map((one) => one.boundingBox()));
  say(head.y >= 0 && line.y >= head.y + head.height && line.y + line.height <= row.y + 1 && row.y + row.height <= 501, 'the line that he writes stands between the header and the signs', [head, line, row].map(({ y, height }) => `${Math.round(y)}+${Math.round(height)}`).join(' '));
  disk.write(AT, '// by Claude\n');
  await page.getByText('app.ts was changed on mercy').waitFor();
  await page.setViewportSize({ width: 390, height: 844 });
  const { x, y, width, height } = await button(page, 'Compare').boundingBox();
  await page.touchscreen.tap(x + width / 2, y + height / 2);
  await page.waitForTimeout(500);
  say(await page.getByText(/green is yours/).count() === 1, 'a tap on [Compare] while the keyboard is open does what it says');
  await close();
}
