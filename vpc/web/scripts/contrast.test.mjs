// The contrast tool waits for the page to stand before it reads, and leaves it standing.   node --test scripts/contrast.test.mjs
import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { chrome } from './chrome.mjs';
import { contrast } from './contrast.mjs';

let browser;
before(async () => { browser = await (await import('@playwright/test')).chromium.launch(chrome); });
after(async () => { await browser.close(); });

async function inPage(html, look) {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await context.newPage();
  await page.setContent(`<body style="margin:0">${html}`);
  try { return await look(page); } finally { await context.close(); }
}

test('a text that is still on its way to its colour is read in the colour that it comes to', async () => {
  const found = await inPage('<p style="color:#000;transition:color .6s">fading</p>', async (page) => {
    await page.evaluate(() => { const text = document.querySelector('p'); text.getBoundingClientRect(); text.style.color = '#ccc'; });
    return contrast(page);
  });
  assert.match(found.join('\n'), /^p "fading": [0-9.]+:1, needs 4\.5$/);
});

test('a list that moves between the reading and the photograph is no fault, and one that stays is', async () => {
  // The box goes under the words when the tool hides the letters: once, as a row that moves, or each time.
  const moving = (times) => `<p style="margin:0;height:20px;position:relative">chrome</p><div id="box" style="position:absolute;top:300px;width:200px;height:20px;background:#000;z-index:-1"></div><script>
    let left = ${times};
    new MutationObserver((all) => { const box = document.getElementById('box');
      if (all.some(({ addedNodes }) => [...addedNodes].some((node) => node.textContent.includes('text-fill-color'))) && left > 0) { left -= 1; box.style.top = '0'; } else box.style.top = '300px';
    }).observe(document.documentElement, { childList: true, subtree: true });
  </script>`;
  assert.deepEqual(await inPage(moving(1), contrast), []);
  assert.match((await inPage(moving(9), contrast)).join('\n'), /^p "chrome": 1\.00:1, needs 4\.5$/);
});

test('a list that draws only what is in view shows its rows again when the tool is done with it', async () => {
  // As a virtual list does: what is in view is drawn a moment after a scroll.
  const list = `<div id="box" style="height:200px;overflow:auto"><div id="all" style="height:2000px;position:relative"></div></div><script>
    const [box, all] = [document.getElementById('box'), document.getElementById('all')];
    const draw = () => { const from = Math.floor(box.scrollTop / 40); all.innerHTML = [0, 1, 2, 3, 4].map((i) =>
      '<p data-row="' + (from + i) + '" style="position:absolute;margin:0;top:' + (from + i) * 40 + 'px">row ' + (from + i) + '</p>').join(''); };
    box.addEventListener('scroll', () => setTimeout(draw, 40));
    draw();
  </script>`;
  const there = await inPage(list, async (page) => { await contrast(page); return page.evaluate(() => Boolean(document.querySelector('[data-row="0"]'))); });
  assert.equal(there, true);
});
