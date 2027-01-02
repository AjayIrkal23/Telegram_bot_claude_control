// A name that is cut in the middle is two spans side by side (kit/FileName.tsx): `fit` takes them for one word, and any
// other two texts that touch are still told.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { chromium } from '@playwright/test';
import { chrome } from '../scripts/chrome.mjs';
import { misfits } from '../scripts/misfits.mjs';

test('the halves of one word may touch, two other texts may not', async () => {
  const browser = await chromium.launch(chrome);
  try {
    const page = await browser.newPage();
    const found = async (mark) => {
      await page.setContent(`<div style="display:flex"><span ${mark} style="display:flex"><span>a-very-long-name-of</span><span>-a-file.txt</span></span></div>`);
      return page.evaluate(misfits);
    };
    assert.ok((await found('')).some((line) => line.includes('touches')), 'two texts without the mark are told');
    assert.deepEqual(await found('data-word'), []);
  } finally {
    await browser.close();
  }
});
