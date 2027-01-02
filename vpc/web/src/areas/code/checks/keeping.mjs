// What stays, what is quick and what comes later (check.mjs).
import { typePin } from '../../../../scripts/scenes.mjs';
import { stage } from '../../../../scripts/stage.mjs';
import { pc as shell } from '../../terminal/scenes.mjs';
import { locks, pcOf } from '../scenes.mjs';
import { AT } from '../testing/project.ts';
import { at, button, DESK, open, PHONE, say, tapEnd } from './window.mjs';

/** Claude writes above the place where he reads, in a file that git calls changed, and in one that it does not: there the marks since the last commit come in the same frame. */
export async function place(dist) {
  for (const name of ['src/app.ts', 'src/types.ts', 'src/types.ts', 'src/types.ts']) await stays(dist, name);
}

async function stays(dist, name) {
  const text = Array.from({ length: 900 }, (_, i) => `line ${i + 1}`).join('\n');
  const { page, disk, close } = await open(dist, { text, size: DESK, path: at(name) });
  await page.locator('.cm-scroller').evaluate((box) => { box.scrollTop = 6000; });
  await page.waitForTimeout(300);
  const seen = () => page.evaluate(() => {
    const { top } = document.querySelector('.cm-scroller').getBoundingClientRect();
    const line = [...document.querySelectorAll('.cm-line')].find((one) => one.getBoundingClientRect().top >= top);
    return [line.textContent, Math.round(line.getBoundingClientRect().top - top)];
  });
  const numbers = () => page.evaluate(() => Number(document.querySelector('.cm-lineNumbers .cm-activeLineGutter, .cm-lineNumbers .cm-gutterElement:nth-child(9)')?.textContent));
  const [before, number] = [await seen(), await numbers()];
  disk.write(at(name),`${Array.from({ length: 30 }, (_, i) => `new ${i}`).join('\n')}\n${text}`);
  for (let i = 0; i < 40 && await numbers() === number; i += 1) await page.waitForTimeout(200);
  await page.waitForTimeout(300);
  const after = await seen();
  say(await numbers() !== number && before[0] === after[0] && Math.abs(before[1] - after[1]) <= 21, `what he reads in ${name} stays where it is when Claude writes above it`, `${before} and ${after}, numbers from ${number} to ${await numbers()}`);
  await close();
}

/** He reads what changed in a file while Claude writes above that place, in one column and in two. */
export async function difference(dist) {
  const text = (word) => Array.from({ length: 400 }, (_, i) => (i % 20 ? `line ${i + 1}` : `${word} ${i + 1}`)).join('\n');
  for (const [name, size] of [['a phone', PHONE], ['a computer', DESK]]) {
    let now = text('new');
    const { page, disk, close } = await open(dist, { size, text: now, acts: { 'code.diff': () => ({ old: text('old'), new: now }) } });
    if (size.touch) await button(page, 'app.ts: files, search and changes').click();
    await page.getByRole('tab', { name: /^Changes/ }).click();
    await page.getByRole('option', { name: /app\.ts/ }).first().click();
    const region = page.getByRole('region', { name: /^app\.ts, / });
    await region.locator('.cm-line').first().waitFor();
    const seen = () => region.evaluate((box) => {
      const { top } = box.getBoundingClientRect();
      const line = [...box.querySelectorAll('.cm-content')].at(-1).querySelectorAll('.cm-line');
      return [...line].find((one) => one.getBoundingClientRect().top >= top)?.textContent;
    });
    await region.evaluate((box) => { for (const one of [box, box.querySelector('.cm-scroller')]) one.scrollTop = 2000; });
    await page.waitForTimeout(400);
    const before = await seen();
    now = `${'above\n'.repeat(30)}${now}\nby Claude`;
    disk.write(AT, now);
    await page.waitForTimeout(4500);                          // the watch of the open files comes every three seconds
    const after = await seen();
    say(before === after && Number(before?.split(' ')[1]) > 100, `what he reads in a difference stays where it is when Claude writes the file, on ${name}`, `${before} and ${after}`);

    // The first fold below the edge: the line in front of what follows it is one of those that it hides.
    const hidden = await region.evaluate((box) => {
      const { top } = box.getBoundingClientRect();
      const all = [...[...box.querySelectorAll('.cm-content')].at(-1).querySelectorAll('.cm-line, .cm-collapsedLines')];
      const at = all.findIndex((one, i) => one.matches('.cm-collapsedLines') && all[i + 1] && one.getBoundingClientRect().top >= top);
      const next = Number(all[at + 1].textContent.split(' ')[1]);
      all[at].click();
      return `line ${next - 1}`;
    });
    const stands = () => region.locator('.cm-line').getByText(hidden, { exact: true }).count();
    await page.waitForTimeout(300);
    const unfolded = await stands();
    now = `${'above\n'.repeat(30)}${now}`;
    disk.write(AT, now);
    await page.waitForTimeout(4500);
    say(unfolded > 0 && await stands() === unfolded, `and what he has unfolded there stays open, on ${name}`, `${hidden}: ${unfolded} and ${await stands()}`);

    if (!size.touch) {
      const wide = await seen();
      const columns = () => region.locator('.cm-content').count();
      const found = [await columns()];
      const places = [];
      for (const width of [900, size.width]) {
        await page.setViewportSize({ width, height: size.height });
        await page.waitForTimeout(500);
        found.push(await columns());
        places.push(await seen());
      }
      say(found.join() === '2,1,2' && places.every((one) => one === wide), 'and he reads on at the same line when two columns become one, and two again', `${wide}, ${places.join(', ')}, columns ${found.join(', ')}`);
    }
    await close();
  }
}

const BIG = (() => { let text = ''; for (let i = 0; text.length < 2_096_900; i += 1) text += `export const value_${i} = compute(${i}, "text ${i % 97}"); // a line like many others\n`; return text; })();
export async function large(dist) {
  for (const [name, size, rate, most] of [['a computer', DESK, 1, 50], ['a phone, 4 times slower', PHONE, 4, 100]]) {
    const { page, cdp, disk, close } = await open(dist, { size, text: 'small', path: at('src/types.ts') });
    disk.write(at('src/big.ts'), BIG);
    if (rate > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate });
    const took = await page.evaluate(async (path) => {
      const began = performance.now();
      dispatchEvent(new PopStateEvent('popstate', { state: { path: ['mercy', 'files', 'code', path], depth: 1 } }));
      while (!document.querySelector('.cm-line')?.textContent.includes('value_0') && performance.now() - began < 15_000) await new Promise((done) => { requestAnimationFrame(done); });
      return performance.now() - began;
    }, at('src/big.ts'));
    await page.waitForTimeout(1500);
    if (size.touch) await tapEnd(page, 3); else await page.locator('.cm-line').nth(3).click();
    await page.evaluate(() => {
      window.took = [];
      let began = 0;
      document.addEventListener('keydown', () => { began = performance.now(); }, true);
      new MutationObserver(() => { if (began) { const from = began; began = 0; requestAnimationFrame(() => window.took.push(performance.now() - from)); } }).observe(document.querySelector('.cm-content'), { subtree: true, childList: true, characterData: true });
    });
    for (let i = 0; i < 40; i += 1) { await page.keyboard.press('abcdefghij'[i % 10]); await page.waitForTimeout(60); }
    const keys = (await page.evaluate(() => window.took)).sort((a, b) => a - b);
    // The best of three: whatever else this PC does at the same time only makes it slower.
    const frames = await page.locator('.cm-scroller').evaluate(async (box) => {
      let best = null;
      for (let round = 0; round < 3; round += 1) {
        const all = [];
        box.scrollTop = 0;
        let last = performance.now();
        for (let i = 0; i < 90; i += 1) { box.scrollTop += i < 60 ? 300 : 40_000; await new Promise((done) => { requestAnimationFrame(done); }); all.push(performance.now() - last); last = performance.now(); }
        all.sort((a, b) => a - b);
        if (!best || all[45] < best[45]) best = all;
      }
      return best;
    });
    say(keys.length > 25 && keys[keys.length >> 1] < most, `2 MB on ${name}: a key`, `opened in ${Math.round(took)} ms, a key median ${keys[keys.length >> 1]?.toFixed(1)} ms, worst ${keys.at(-1)?.toFixed(1)} ms, ${keys.length} keys`);
    say(frames[45] < 34 && frames[85] < 120, `2 MB on ${name}: scrolling`, `median ${frames[45].toFixed(1)} ms a frame, 95 of 100 below ${frames[85].toFixed(1)} ms`);
    await close();
  }
}

const kept = (page) => page.evaluate(() => new Promise((good) => {
  const asked = indexedDB.open('vpc-drafts-mercy');
  asked.onsuccess = () => {
    const base = asked.result;
    if (!base.objectStoreNames.contains('drafts')) { base.close(); good({}); return; }
    const store = base.transaction('drafts').objectStore('drafts');
    const [keys, all] = [store.getAllKeys(), store.getAll()];
    all.onsuccess = () => { base.close(); good(Object.fromEntries(keys.result.map((key, i) => [key, all.result[i].text]))); };
  };
}));
const write = (page, rows) => page.evaluate((list) => new Promise((good) => {                 // as a second window writes; no draft: taken out
  const asked = indexedDB.open('vpc-drafts-mercy');
  asked.onsuccess = () => {
    const change = asked.result.transaction('drafts', 'readwrite');
    for (const [path, draft] of list) if (draft) change.objectStore('drafts').put(draft, path); else change.objectStore('drafts').delete(path);
    change.oncomplete = () => { asked.result.close(); good(); };
  };
}), rows);
export async function drafts(dist) {
  const { page, disk, save, close } = await open(dist, { size: DESK });
  const days = (n) => Math.floor(Date.now() / 1000) - n * 86_400;
  await page.locator('.cm-line').first().click();
  await page.keyboard.press('Home');
  await page.keyboard.type('mine ');
  await page.waitForTimeout(2600);
  say((await kept(page))[AT]?.startsWith('mine import'), 'unsaved text lies in the database of this device after two seconds');
  page.on('dialog', (dialog) => dialog.accept());
  await page.reload();
  await page.locator('.cm-content').first().waitFor();
  await page.waitForTimeout(600);
  say((await page.locator('.cm-line').first().textContent()).startsWith('mine import') && await page.getByLabel('not saved').count() === 1, 'and is there again after the page was loaded anew, with its dot');
  await page.locator('.cm-line').first().click();
  await save();
  await page.waitForTimeout(300);
  say(disk.text(AT).startsWith('mine import') && Object.keys(await kept(page)).length === 0, 'saved, the draft is gone');
  await page.keyboard.type('mine ');
  await page.waitForTimeout(2600);
  await write(page, [[AT, { text: 'of another window', sha256: '0', at: days(0) }]]);
  await save();
  await page.waitForTimeout(300);
  say((await kept(page))[AT] === 'of another window', 'a saving leaves the draft that another window has kept since');
  await write(page, [[AT, null]]);
  disk.write(AT, disk.text(AT), { secret: true });
  await page.keyboard.type("t = 'ghp_EXAMPLE0EXAMPLE0EXAMPLE' ");
  await page.waitForTimeout(2600);
  say(Object.keys(await kept(page)).length === 0 && await page.getByText(/No draft: this file holds a secret/).count() === 1, 'he types on after Save without a click; a text with a secret is not kept, and the page says so');
  await write(page, [[at('src/guard.py'), { text: 'old', sha256: '0', at: days(15) }], [at('src/types.ts'), { text: 'newer', sha256: '0', at: days(13) }]]);
  await page.reload();
  await page.locator('.cm-content').first().waitFor();
  await page.waitForTimeout(600);
  const left = Object.keys(await kept(page));
  say(String(left) === at('src/types.ts'), 'a draft goes after 14 days', left.join(', '));
  const gone = await page.evaluate(() => new Promise((good) => { const ask = indexedDB.deleteDatabase('vpc-drafts-mercy'); ask.onsuccess = () => good(true); setTimeout(() => good(false), 1500); }));
  say(gone, 'the core can delete the database while the editor is open');
  await close();
}

/** The lock comes while he writes: his text stays, he goes on, and Save asks for the PIN and then saves by itself. */
export async function lock(dist) {
  const { page, pcs, disk, save, close } = await open(dist, { size: DESK, text: 'one\n' });
  await page.locator('.cm-line').first().click();
  await page.keyboard.press('Home');
  await page.keyboard.type('mine ');
  await locks(page, pcs);
  const seen = await page.locator('.cm-content').allTextContents();
  say(seen.length === 1 && seen[0].startsWith('mine one') && await page.getByRole('tree').count() === 0, 'after the lock his unsaved text is still there, and nothing else of the PC', seen.join());
  await page.locator('.cm-line').first().click();
  await page.keyboard.press('Home');
  await page.keyboard.type('more ');
  await save();
  say(disk.text(AT) === 'one\n', 'Save writes nothing before the unlock');
  await typePin(page);
  await page.getByRole('dialog').getByRole('button', { name: /^Unlock / }).click();
  await page.getByRole('tree').waitFor();
  await page.waitForTimeout(500);
  say(disk.text(AT) === 'more mine one\n' && (await page.locator('.cm-line').first().textContent()) === 'more mine one', 'and goes on by itself after it', JSON.stringify(disk.text(AT)));
  await close();
}

const scripts = (page) => page.evaluate(() => performance.getEntriesByType('resource').filter(({ name }) => name.endsWith('.js')).map(({ name, decodedBodySize }) => [name.split('/').at(-1), Math.round(decodedBodySize / 1000)]));
/** Home does not fetch the editor, and the editor does not fetch the terminal. */
export async function later(dist) {
  const home = await stage({ dist, size: DESK, door: 'web', path: [], pcs: { mercy: pcOf() } });
  await home.page.waitForTimeout(1200);
  const first = (await scripts(home.page)).map(([name]) => name);
  await home.close();
  const { page, close } = await open(dist, { size: DESK });
  const more = (await scripts(page)).filter(([name]) => !first.includes(name));
  say(more.some(([name]) => name.startsWith('CodePage')) && !first.some((name) => /CodePage|Workbench/.test(name)) && !more.some(([name]) => name.startsWith('pane')), 'the editor comes when a file is opened, the terminal when he wants one', more.map(([name, size]) => `${name} ${size} KB`).join(', '));
  await close();
}

/** The terminal beside keeps its picture when the file changes and when it is hidden. */
export async function terminal(dist) {
  const { page, pcs, close } = await stage({ dist, size: DESK, door: 'web', path: ['mercy', 'overview'], pcs: { mercy: pcOf() } });
  await shell(page, { shows: 'mercy$ stays here' });
  await page.evaluate((path) => dispatchEvent(new PopStateEvent('popstate', { state: { path: ['mercy', 'files', 'code', path], depth: 1 } })), AT);
  const text = page.locator('.cm-content').first();
  await text.waitFor();
  await text.click();
  await page.keyboard.press('Control+Backquote');
  const picture = page.locator('.xterm-screen').first();
  await picture.waitFor();
  await page.waitForTimeout(500);
  const asked = () => pcs.mercy.ran.filter(({ act }) => act === 'term.attach').length;
  const before = asked();
  await page.locator('[role=treeitem]', { hasText: 'guard.py' }).click();
  await page.locator('.cm-line', { hasText: 'Looks whether' }).waitFor();
  await text.click();
  await page.keyboard.press('Control+Backquote');
  say(!await picture.isVisible(), 'the key that brings the terminal takes it away');
  await page.keyboard.press('Control+Backquote');
  await page.waitForTimeout(300);
  say(await picture.isVisible() && asked() === before && before === 1, 'and it is the same one, connected all the time', `${before} connection`);
  await close();
}
