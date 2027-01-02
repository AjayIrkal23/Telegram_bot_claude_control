// Scenario 23 (tests.md 2): two terminals side by side, one of each PC, come back after a reload; find and jump between
// prompts in 5,000 lines; a saved command of a folder runs with two taps; a stand-in of Claude Code gets Shift+Tab, Esc,
// a new line, three pasted lines as one paste, the arrows of its question, and its true colour reaches the page.
import { join } from 'node:path';
import type { Page } from '@playwright/test';
import { expect, folderOf, go, into, open, reload, shown, test, type, type World } from './work/pc.ts';

test.use({ pcs: ['mercy', 'girni'] });

const CLAUDE = join(import.meta.dirname, '../../tests/data/term_files/fake_claude.py');
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });

/** The browser is paired with girni too, and both are unlocked. */
async function both(world: World): Promise<Page> {
  const page = await into(world, 'mercy');
  await go(page, 'girni', 'connect');
  await world.pairByCode(page, 'girni');
  await button(page, 'Unlock girni').first().click();
  await world.unlock(page);
  return page;
}

/** One terminal of mercy, open and in front. */
async function one(world: World, title: string) {
  const page = await into(world);
  await go(page, 'mercy', 'terminal');
  const id = await open(world, page, { folder: folderOf(world), title });
  return { page, id };
}

test('two terminals side by side, one of each PC, come back after a reload', async ({ world }) => {
  const page = await both(world);
  await go(page, 'girni', 'terminal');
  const there = await open(world, page, { pc: 'girni', folder: folderOf(world, 'girni'), title: 'there' });
  await go(page, 'mercy', 'terminal');
  const here = await open(world, page, { folder: folderOf(world), title: 'here' });
  await button(page, 'Split').click();
  await page.getByRole('radio', { name: 'girni' }).or(page.getByRole('tab', { name: 'girni' })).or(button(page, 'girni')).last().click();
  await page.getByText('there', { exact: true }).last().click();
  await expect(page.locator('.xterm-screen:visible')).toHaveCount(2);
  await type(page, 'echo left-$((2+2))\n', 0);
  await expect.poll(() => shown(world, here)).toContain('left-4');
  await type(page, 'echo right-$((3+3))\n', 1);
  await expect.poll(() => shown(world, there, { pc: 'girni' })).toContain('right-6');

  await reload(page);
  await go(page, 'mercy', 'terminal');
  await expect(page.locator('.xterm-screen:visible')).toHaveCount(2, { timeout: 30_000 });
  await type(page, 'echo back-$((5+5))\n', 1);
  await expect.poll(() => shown(world, there, { pc: 'girni' })).toContain('back-10');
});

test('find and jump between prompts in 5,000 lines; a saved command of the folder runs with two taps', async ({ world }) => {
  const { page, id } = await one(world, 'long');
  for (const line of ['seq 1 2500', 'echo needle-$((3+4))', 'seq 2501 5000']) {
    await type(page, `${line}\n`);
    await page.waitForTimeout(700);
  }
  await expect.poll(() => shown(world, id), { timeout: 30_000 }).toMatch(/\n5000 *\n/);     // tmux -J keeps the spaces at a line's end
  await button(page, 'History').first().click();
  const log = page.getByRole('log');
  await expect(log).toContainText('5000');
  // Only the last 1000 lines come at once; looking for something brings the rest, and with it the prompts further up.
  await page.getByLabel('Find in long').fill('needle-7');
  await expect(page.locator('mark[data-now]')).toHaveText('needle-7');
  const at = () => log.evaluate((element) => element.scrollTop);
  // The needle stands in the middle of the 5,000 lines: the command before it is the first one, the one after it lies back.
  const found = await at();
  await button(page, 'Command before').click();
  await expect.poll(at).toBeLessThan(found);
  const first = await at();
  await button(page, 'Command after').click();
  // Soft, so that the rest is still worked: "Command after" finds the prompt that it has just shown again (findings V21).
  await expect.soft.poll(at, { timeout: 5000 }).toBeGreaterThan(first);
  await button(page, 'Back to the terminal').click();

  await button(page, 'Commands').first().click();
  await button(page, 'Save one').click();
  await page.getByLabel('Command', { exact: true }).fill('echo saved-$((5*5))');
  await page.getByLabel('Name', { exact: true }).fill('five');
  await button(page, 'Save').click();
  const saved = page.getByRole('dialog').getByText('five', { exact: true });
  await saved.click();
  expect(shown(world, id)).not.toContain('saved-25');            // the first tap only chooses it
  await saved.click();
  await expect.poll(() => shown(world, id)).toContain('saved-25');
});

test('a stand-in of Claude Code gets its keys, a paste of three lines as one, and its colour reaches the page', async ({ world }) => {
  const page = await into(world);
  const frames: string[] = [];
  page.on('websocket', (socket) => socket.on('framereceived', ({ payload }) => frames.push(payload.toString())));
  await go(page, 'mercy', 'terminal');
  const id = await open(world, page, { folder: folderOf(world), title: 'claude' });
  const says = (words: string) => expect.poll(() => shown(world, id), { timeout: 20_000 }).toContain(words);
  await type(page, `python3 ${CLAUDE}\n`);
  await says('Welcome to Claude Code');
  await expect.poll(() => frames.join('').includes('38;2;215;119;87')).toBe(true);        // 24-bit, not one of 256

  await page.keyboard.press('Shift+Tab');
  await says('mode: accept edits');
  await page.keyboard.press('Escape');
  await says('interrupted');
  await page.keyboard.type('first');
  await page.keyboard.press('Shift+Enter');
  await page.keyboard.type('second');
  await page.keyboard.press('Enter');
  await says('you said: first|second');

  await button(page, 'More').click();
  await page.getByRole('dialog').getByRole('button', { name: 'Paste' }).last().click();
  await page.getByLabel('Text to paste').fill('line one\nline two\nline three');
  await button(page, 'Paste 3 lines').click();
  await says('pasted 3 lines');
  await page.locator('.xterm-screen:visible').first().click();
  await page.keyboard.press('Enter');
  await says('you said: line one|line two|line three');

  await page.keyboard.type('ask');
  await page.keyboard.press('Enter');
  await says('Do you want to make this edit');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await says('chosen: 2. Yes, and do not ask again');
});
