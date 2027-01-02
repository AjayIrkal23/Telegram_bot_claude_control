// Scenario 15 (tests.md 2): pictures for the eye, at 390×844 and 1440×900, light and dark, into the output folder of each
// test below test-results/. Each picture is taken only once its scene stands.
import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { proven } from './app/steps.ts';
import { expect, folderOf, go, open, test, type, type World } from './work/pc.ts';

/** A repository with one saved change, for the files, the editor and the difference. */
function repo(world: World): string {
  const dir = join(folderOf(world), 'repo');
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'a.txt'), 'one\ntwo\nthree\n');
  writeFileSync(join(dir, 'notes.md'), '# Notes\n\nA file to look at.\n');
  const git = (...args: string[]) => execFileSync('git', ['-C', dir, '-c', 'user.name=t', '-c', 'user.email=t@example.org', ...args]);
  git('init', '-q', '-b', 'main');
  git('add', '-A');
  git('commit', '-qm', 'first');
  writeFileSync(join(dir, 'a.txt'), 'one\ntwo, changed\nthree\nfour\n');
  return dir;
}

for (const size of ['phone', 'desk'] as const) {
  for (const theme of ['light', 'dark'] as const) {
    test(`pictures: ${size}, ${theme}`, async ({ world }, info) => {
      test.setTimeout(300_000);
      const dir = repo(world);
      const page = await world.open('mercy', { size, theme });
      const shot = async (name: string) => {
        await page.waitForTimeout(700);
        await page.screenshot({ path: info.outputPath(`${name}.png`) });
      };
      await world.pairByCode(page, 'mercy');
      await page.getByRole('button', { name: 'Unlock mercy', exact: true }).first().click();
      await expect(page.getByRole('dialog', { name: 'Unlock mercy' })).toBeVisible();
      await shot('unlock');
      await world.unlock(page);
      await go(page);
      await expect(page.getByText('mercy').first()).toBeVisible();
      await shot('home');

      await go(page, 'mercy', 'terminal');
      const id = await open(world, page);
      if (size === 'desk') await type(page, 'ls -la\n');
      else {                                                                 // a phone types into the line below
        await page.getByPlaceholder('Type a command here').fill('ls -la');
        await page.getByPlaceholder('Type a command here').press('Enter');
      }
      await expect(page.locator('.xterm-screen:visible').first()).toBeVisible();
      await shot('terminal');
      if (size === 'desk') {
        await go(page, 'mercy', 'terminal');
        await open(world, page);
        await page.getByRole('button', { name: 'Split', exact: true }).click();
        await expect(page.locator('.xterm-screen:visible')).toHaveCount(2);
        await shot('terminal-two');
      }
      expect(id).toBeTruthy();

      await go(page, 'mercy', 'files', 'at', dir);
      await expect(page.getByRole('button', { name: 'notes.md', exact: true }).first()).toBeVisible();
      await shot('files');
      await go(page, 'mercy', 'files', 'code', join(dir, 'a.txt'));
      await expect(page.locator('.cm-content:visible', { hasText: 'two, changed' }).first()).toBeVisible({ timeout: 30_000 });
      await shot('editor');
      const changes = page.getByRole('tab', { name: /^Changes/ }).first();
      if (!await changes.isVisible()) await page.getByRole('button', { name: /files, search and changes$/i }).first().click();
      await changes.click();
      await page.getByRole('option').or(page.getByRole('button')).filter({ hasText: 'a.txt' }).last().click();
      await expect(page.locator('.cm-deletedChunk, .cm-mergeView, .cm-changedLine').first()).toBeVisible({ timeout: 30_000 });
      await shot('editor-difference');
      if (size === 'desk') await page.getByRole('button', { name: /, Ctrl `$/ }).click();
      else await page.getByRole('tab', { name: 'Terminal', exact: true }).click();
      await expect(page.locator('.xterm-screen:visible').first()).toBeVisible({ timeout: 30_000 });
      await shot('editor-beside-terminal');

      // As he would go on: a step back in the history would close the terminal beside the editor first.
      await page.getByRole('navigation', { name: 'Parts of mercy' }).getByText('Screen', { exact: true }).click();
      await expect(page.getByRole('img', { name: /of mercy, live$/ })).toBeVisible({ timeout: 30_000 });
      await page.waitForTimeout(1500);
      await shot('screen');
      const edge = page.getByRole('separator', { name: 'Size of the mouse area' });
      if (size === 'phone') {
        for (let i = 0; i < 20; i++) await edge.press('ArrowUp');
        await expect(edge).toHaveAttribute('aria-valuenow', '80');
        await edge.blur();                                                  // else its focus ring is in the picture
        await shot('screen-mouse-most');
        for (let i = 0; i < 20; i++) await edge.press('ArrowDown');
        await expect(edge).toHaveAttribute('aria-valuenow', '0');
        await edge.blur();
        await shot('screen-mouse-closed');
      }

      await go(page, 'mercy', 'settings');
      await expect(page.getByRole('main')).toContainText('Wi-Fi');
      await shot('settings');
      await go(page, 'mercy', 'settings', 'pcs', 'add');
      const none = page.getByRole('tab', { name: 'No', exact: true });
      await proven(world, page, () => none.isVisible());
      await none.click();
      await page.getByRole('button', { name: 'Make an invitation', exact: true }).click();
      await expect(page.getByRole('button', { name: /^Hold to / })).toBeVisible();
      await shot('hold-sheet');
      await page.keyboard.press('Escape');
      await expect(page.getByRole('button', { name: /^Hold to / })).toHaveCount(0);
      await go(page, 'mercy', 'settings', 'app');
      const notes = page.getByRole('heading', { name: /^Notifications on this/ });
      await notes.scrollIntoViewIfNeeded();
      await expect(notes).toBeVisible();
      await shot('notifications');

      // A newer build in its `config.json`: the page asks for it as it comes up, and says what is new.
      const config = join(world.about.pcs.mercy.dir, 'web/config.json');
      writeFileSync(config, JSON.stringify({ ...JSON.parse(readFileSync(config, 'utf8')) as object, build: '2099-01-02.1',
        changes: [{ build: '2099-01-02.1', what: ['Talk with the people at a PC.', 'Your PCs can be taken off the list.'] }] }));
      await go(page);
      await page.reload();
      await expect(page.getByRole('dialog', { name: 'New version of Docketrun Assist' })).toBeVisible({ timeout: 30_000 });
      await shot('new-version');

      await world.off('mercy');
      await page.goto(world.url('mercy'));
      await expect(page.getByText('mercy does not answer')).toBeVisible({ timeout: 15_000 });
      await shot('offline');
    });
  }
}
