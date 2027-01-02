// The words that a run records for a picture: all that can be read there, also what lies behind a long page, in a field or on top
// of the body, and no password. `reads` of a looker is judged against them (verdicts.mjs).
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { chromium } from '@playwright/test';
import { chrome } from '../scripts/chrome.mjs';
import { marked, showing, withPlanted } from './runtime/planted-run.mjs';
import { shootFrames, shootStates } from './runtime/shoot.mjs';
import { takeStep } from './runtime/step.mjs';
import { readsTrue } from './verdicts.mjs';

const LONG = `<p>girni</p><p>${'filler '.repeat(700)}</p>`;
const PAGE = `<!doctype html><body>${LONG}
  <input value="notes"><input placeholder="Find an app"><input placeholder="Search all machines" value="harbour">
  <input type="password" value="tr0ubadour"><input autocomplete="current-password" value="correcthorse"><input value="unseenvalue" style="display:none">
  <select><option>Africa/Cairo</option><option selected>Asia/Kolkata</option></select>
  <dialog id="sheet"><p>Turn off Bluetooth on mercy?</p></dialog>
  <script>
    document.getElementById('sheet').showModal();
    const popup = document.createElement('dialog');          // as Telegram's own popup: outside the body
    popup.textContent = 'Yes, change it on mercy';
    document.documentElement.append(popup);
    popup.showModal();
  </script></body>`;

const reads = (text, words) => readsTrue(words, { text, caption: '' });

test('a step records what he typed, a placeholder, a sheet behind a long page and a popup, and never a password', { timeout: 60_000 }, async () => {
  const shot = mkdtempSync(join(tmpdir(), 'vpc-qa-seen-'));
  const browser = await chromium.launch(chrome);
  try {
    const page = await browser.newPage();
    await page.setContent(PAGE);
    const { text } = await takeStep({ page }, async () => {}, { place: 'p', scene: { name: 's' }, size: 'phone', number: 1, shot, root: '/', placeOf: (key) => key, expect: {} });
    for (const words of ['notes', 'Find an app', 'Asia/Kolkata', 'Turn off Bluetooth on', 'Yes, change it on', 'harbour']) assert.ok(reads(text, words), words);
    for (const secret of ['tr0ubadour', 'correcthorse', 'unseenvalue']) assert.ok(!text.includes(secret), secret);
    assert.ok(!reads(text, 'Search all machines'), 'the placeholder of a filled field is not on the picture');
    assert.ok(!reads(text, 'Restart the other computer'), 'a wrong word is still refused');
  } finally {
    await browser.close();
    rmSync(shot, { recursive: true, force: true });
  }
});

test('the pages, the frames and the presses record the same words', { timeout: 120_000 }, async () => {
  await withPlanted(async ({ work, run, open }) => {
    const html = marked(`${LONG}<input value="notes"><button id="go">Go</button>`, "mark('go', ['onClick'], 'src/main.tsx:1:1').onclick = (event) => { event.target.textContent = 'Gone'; };");
    const opened = async () => showing(open, html);
    const more = { open: opened, dir: join(work, 'pictures'), root: work };
    const { cells } = await shootStates({ ...more, scenes: [{ name: 'one' }], states: {}, wanted: 0 });
    const { entries } = await shootFrames({ ...more, scenes: [{ name: 'one' }], states: { 'one:filled': { scene: 'one' } }, tool: { strip: async () => {} }, measure: async () => [] });
    const { presses } = await run({ open: opened });
    for (const [of, one] of [['a page', cells[0]], ['a frame', entries[0]], ['a press', presses[0]]]) assert.ok(reads(one.text, 'notes'), of);
  });
});
