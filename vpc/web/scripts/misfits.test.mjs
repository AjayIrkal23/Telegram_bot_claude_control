// What misfits.mjs says to a page with one fault in it, and to one that is right.   node --test scripts/misfits.test.mjs
import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { chromium } from '@playwright/test';
import { chrome } from './chrome.mjs';
import { focusField, misfits } from './misfits.mjs';

let browser;
before(async () => { browser = await chromium.launch(chrome); });
after(() => browser.close());

/** `html` in the window of a phone, and what `work` makes of it. */
async function inPage(html, work) {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  const page = await context.newPage();
  await page.setContent(`<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><body style="margin:0">${html}`);
  try { return await work(page); } finally { await context.close(); }
}
const said = (html) => inPage(html, (page) => page.evaluate(misfits, false));

const BUTTON = 'width:120px;height:48px;margin:0;box-sizing:border-box';
const LONG = 'A name that does not fit in here';
const CUT = 'overflow:hidden;white-space:nowrap';
const bar = '<nav style="position:fixed;bottom:0;left:0;right:0;height:60px;background:#ddd">Overview</nav>';
const HINT = '<input placeholder="Search the PCs" style="width:170px;height:48px;padding:0 44px 0 12px;box-sizing:border-box;font:16px monospace">';
const over = (css) => `<div style="position:absolute;background:#fff;${css}"></div>`;
// Two lines of 20 px and 6 px of room below them, in which the top of the third one stands.
const CLAMP = 'width:120px;margin:0;padding:0 0 6px;font:16px/20px monospace;display:-webkit-box;-webkit-box-orient:vertical;overflow:hidden;-webkit-line-clamp:2';

const FAULTS = {
  'the end of a label lies under something': [`<div style="position:relative"><button style="width:300px;height:48px">Restart mercy now</button>${over('left:180px;top:0;width:200px;height:48px')}</div>`, /^button "Restart mercy now" is covered by div$/],
  'half of a text lies under something': [`<div style="position:relative"><p style="margin:0;width:300px">A name that is long and goes on</p>${over('left:150px;top:0;width:200px;height:30px')}</div>`, /^p ".*" is covered by div$/],
  'the second line of a text lies under something': [`<div style="position:relative"><p style="margin:0;width:120px;line-height:20px">One two three four five six seven eight</p>${over('left:0;top:22px;width:200px;height:60px')}</div>`, /^p ".*" is covered by div$/],
  'a name is squeezed to nothing': [`<div style="display:flex;width:200px"><span data-cut style="flex:1;min-width:0;${CUT}">mercy</span><button style="flex:none;width:200px;height:48px">Long</button></div>`, /has no room at all$/],
  'a flex box draws no "…"': [`<div data-cut style="display:flex;width:80px;text-overflow:ellipsis;${CUT}">${LONG}</div>`, /is cut off without "…"$/],
  'a part of a cut box runs out of it': [`<div data-cut style="display:flex;width:80px;${CUT}"><span>${LONG}</span></div>`, /^span ".*" is cut off without "…"$/],
  'line-clamp does nothing in an ordinary block': [`<div data-cut style="width:80px;height:20px;overflow:hidden;-webkit-line-clamp:1;line-height:20px">${LONG}</div>`, /is cut off below without "…"$/],
  'a page that cannot scroll is too long': [`<style>html,body{height:100%;overflow:hidden}</style><div style="height:1200px"></div><button style="${BUTTON}">Below</button>`, /^body ".*" is cut off below by \d+ px$/],
  'a sheet cuts its own content': [`<dialog style="height:200px;overflow:hidden;padding:0;border:0"><div style="height:300px">Text</div><button style="${BUTTON}">Yes</button></dialog><script>document.querySelector('dialog').showModal()</script>`, /^dialog ".*" is cut off below by \d+ px$/],
  'a hint is wider than its field': ['<input placeholder="Search settings, files, commands and PCs" style="width:120px;height:48px">', /^input "Search .*" is too narrow for its words by \d+ px$/],
  'a hint is wider than the place between the paddings of its field': [HINT, /^input "Search the PCs" is too narrow for its words by 2\d px$/],
  'a choice is wider than its field': ['<select style="width:60px;height:48px"><option>A very long choice that nobody can read</option></select>', /^select ".*" is too narrow for its words by \d+ px$/],
  'two texts lie over each other': ['<div style="position:relative;height:40px"><span style="position:absolute;left:0;top:0">Processor load of this PC</span><span style="position:absolute;left:100px;top:0">12 percent of all</span></div>', /^span "12 percent of all" lies over span/],
  'two texts read as one word': ['<div style="display:flex"><span>Load</span><span>mercy at 21:58</span></div>', /^span "mercy at 21:58" touches span "Load"$/],
  'a text runs over the next one': ['<div style="display:flex;gap:4px"><div style="width:60px"><span style="white-space:nowrap">Processor load</span></div><div>12 percent</div></div>', /^div "Processor load" runs out of its place by \d+ px$/],
  'a danger button and its neighbour have other parents': [`<div style="display:flex;gap:2px"><div><div><button data-kind="danger" style="${BUTTON}">Off</button></div></div><div><div><button style="${BUTTON}">Cancel</button></div></div></div>`, /^button "Off" stands 2 px from button "Cancel"$/],
  'a bar covers the last row for ever': [`<div style="height:2000px">Top</div><p>Last row</p>${bar}`, /^p "Last row" is covered by nav "Overview"$/],
  'the last line that a clamp keeps lies under something': [`<h2 data-cut style="${CLAMP}">Address of a network with a long name</h2>${over('left:0;top:22px;width:200px;height:24px')}`, /^h2 ".*" is covered by div$/],
};
for (const [name, [html, line]] of Object.entries(FAULTS)) {
  test(`named: ${name}`, async () => { const found = await said(html); assert.ok(found.some((what) => line.test(what)), JSON.stringify(found)); });
}

const RIGHT = {
  'a round button and a line of text': `<p>One line, <b>and</b> <i>more</i></p><button style="${BUTTON};border-radius:24px">Go</button>`,
  'texts that end with "…"': `<p data-cut style="width:80px;text-overflow:ellipsis;${CUT}">A name <b>that does not</b> fit</p>
    <div style="display:flex;width:120px"><span data-cut style="min-width:0;text-overflow:ellipsis;${CUT}">${LONG}</span><span style="margin-left:8px">12 %</span></div>
    <p data-cut style="width:80px;text-overflow:ellipsis;${CUT}">${LONG}<!-- --> on <!-- -->mercy</p>
    <p data-cut style="width:80px;display:-webkit-box;-webkit-box-orient:vertical;overflow:hidden;-webkit-line-clamp:2">${LONG}, not at all</p>`,
  'a field with a sign and a button on it': `<div style="position:relative"><input value="abc" style="width:300px;height:48px;padding:0 44px;box-sizing:border-box">
    <svg width="20" height="20" style="position:absolute;left:12px;top:14px"></svg><button style="position:absolute;left:256px;top:2px;width:44px;height:44px">x</button></div>`,
  'a hint that just fits between the paddings of its field': HINT.replace('170px', '200px'),
  'a hint that fits as the page sets it, which a canvas does not know all of': HINT.replace('monospace', 'monospace;letter-spacing:-2px'),
  'a sentence in a sheet that is longer than the sheet': `<dialog style="padding:0;border:0"><div style="height:200px;overflow:auto"><p style="margin:0">${'word '.repeat(400)}</p></div></dialog>
    <script>document.querySelector('dialog').showModal(); document.querySelector('dialog div').scrollTop = 1e5</script>`,
  'a title over two lines, with the name of its PC right under the "…"': `<div style="width:120px;font:16px/20px monospace"><h2 data-cut style="margin:0;font:inherit;line-height:20.6px;display:-webkit-box;-webkit-box-orient:vertical;overflow:hidden;-webkit-line-clamp:2">Address of a network with a long name</h2><p style="margin:-1px 0 0">mercy</p></div>`,
  'the top of a line that a clamp has taken, with the name of a PC over it': `<h2 data-cut style="${CLAMP}">Address of a network with a long name</h2><p class="owner" style="margin:-6px 0 0;position:relative">mercy</p>`,
  'a row with a second button on its end':`<div style="position:relative;width:300px"><button style="width:100%;height:48px;text-align:left">mercy</button>
    <button aria-label="More" style="position:absolute;right:-12px;top:2px;width:44px;height:44px"></button></div>`,
  'a text longer than the window, which he scrolls past a bar': `<p style="font-size:30px;margin:0">${'word '.repeat(150)}</p><div style="height:80px"></div>${bar}`,
  'a folded part that nobody shall read': '<div style="height:0;overflow:hidden" aria-hidden="true">folded</div><p>Seen</p>',
};
for (const [name, html] of Object.entries(RIGHT)) test(`left alone: ${name}`, async () => { assert.deepEqual(await said(html), []); });

test('nothing that he reads or presses lies under a notch', async () => {
  const sheet = (safe) => `<header style="position:fixed;top:0;left:0;right:0;${safe}"><button style="${BUTTON}">Back</button></header>
    <main style="padding:200px 60px"><p>Read</p></main>`;
  const [under, clear] = await inPage('', async (page) => {
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Emulation.setSafeAreaInsetsOverride', { insets: { top: 47, bottom: 34, left: 0, right: 0 } });
    const both = [];
    for (const safe of ['', 'padding-top:env(safe-area-inset-top)']) {
      await page.evaluate((html) => { document.body.innerHTML = html; }, sheet(safe));
      both.push(await page.evaluate(misfits, false));
    }
    return both;
  });
  assert.deepEqual(under, ['button "Back" lies under the edge that the phone keeps for itself']);
  assert.deepEqual(clear, []);
});

test('every box stands where it stood when the page has been measured', async () => {
  const at = await inPage(`<div style="height:3000px">Top</div><p>End</p>`, async (page) => {
    await page.evaluate(() => window.scrollTo(0, 700));
    await page.evaluate(misfits, false);
    return page.evaluate(() => window.scrollY);
  });
  assert.equal(at, 700);
});

/** Opens the keyboard on the first or the last field, as fit.mjs does. */
const typing = (html, last = false) => inPage(html, async (page) => {
  if (!await page.evaluate(focusField, last)) return null;
  await page.setViewportSize({ width: 390, height: 544 });
  await page.waitForTimeout(120);
  return page.evaluate(misfits, true);
});
const FIELD = '<input style="height:48px;width:200px">';

test('the keyboard is opened on the last field too, and on an editor', async () => {
  const page = `${FIELD}<div style="height:560px"></div><div style="position:fixed;top:600px"><input aria-label="Last" style="height:48px"></div>`;
  assert.deepEqual((await typing(page)).filter((what) => what.includes('keyboard')), []);
  assert.deepEqual((await typing(page, true)).filter((what) => what.includes('keyboard')), ['input "Last" is hidden by the keyboard']);
  assert.equal(await typing(FIELD, true), null);          // the first is not measured twice
  assert.equal(await typing(`<fieldset disabled>${FIELD}</fieldset>`), null);          // greyed with all around it: nobody can type there
  assert.notEqual(await typing('<div contenteditable="true" style="min-height:48px">code</div>'), null);
});

test('a field that a bar covers while he types, and one that the page takes away', async () => {
  const drawn = `<div style="position:relative"><textarea style="position:absolute;opacity:0;width:20px;height:20px"></textarea><p style="position:relative;margin:0">what a terminal prints</p></div>`;
  assert.deepEqual((await typing(drawn)).filter((what) => what.includes('while he types')), []);
  const covered = `<div style="height:480px"></div>${FIELD}${bar.replace('60px', '90px')}<div style="height:480px"></div>`;
  assert.ok((await typing(covered)).includes('input is covered by nav "Overview" while he types'));
  const gone = `${FIELD}<script>addEventListener('resize', () => document.activeElement.blur())</script>`;
  assert.ok((await typing(gone)).includes('the field loses the cursor when the keyboard opens'));
});
