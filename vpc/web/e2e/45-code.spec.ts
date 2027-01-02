// Scenario 22 (tests.md 2): a repository of the test opened from Files, from the Claude page and from a path in a terminal
// at its line; a saved change that git status beside it shows; a file that the terminal writes meanwhile (no blind save);
// unsaved text after the page is closed, but none of .env; search, tree, changes and difference as git has them.
import type { Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, folderOf, go, into, open, shown, terminals, test, tmux, type, type World } from './work/pc.ts';

function repo(world: World): string {
  const dir = join(folderOf(world), 'repo');
  mkdirSync(join(dir, 'sub'), { recursive: true });
  writeFileSync(join(dir, 'a.txt'), 'one\nneedle in a\nthree\n');
  writeFileSync(join(dir, 'b.txt'), 'needle in b\n');
  writeFileSync(join(dir, 'sub', 'c.ts'), 'const x = 1;\n\n// needle in c\n');
  writeFileSync(join(dir, '.gitignore'), '.env\n');
  const git = (...args: string[]) => execFileSync('git', ['-C', dir, '-c', 'user.name=t', '-c', 'user.email=t@example.org', ...args]);
  git('init', '-q', '-b', 'main');
  git('add', '-A');
  git('commit', '-qm', 'first');
  writeFileSync(join(dir, '.env'), 'TOKEN=abc123\n');
  return dir;
}
const editor = (page: Page) => page.locator('.cm-content:visible').first();
const holds = (page: Page, words: string) => expect(page.locator('.cm-content:visible', { hasText: words }).first()).toBeVisible({ timeout: 30_000 });
const write = async (page: Page, words: string) => {
  await editor(page).click();
  await page.keyboard.press('Control+End');
  await page.keyboard.type(words);
};
const openCode = async (page: Page, ...path: string[]) => {
  await go(page, 'mercy', 'files', 'code', ...path);
  await editor(page).waitFor();
};
/** The parts beside the text: the tree, the search and the changes. */
async function side(page: Page, view: string | RegExp) {
  const tab = page.getByRole('tab', { name: view }).first();
  if (!await tab.isVisible()) await page.getByRole('button', { name: /files, search and changes$/i }).first().click();
  await tab.click();
}

test('opened from Files, from Claude and from a terminal; saved, seen by git, and never over what the terminal wrote', async ({ world }) => {
  const dir = repo(world);
  const page = await into(world);
  await go(page, 'mercy', 'files', 'at', dir);
  await page.getByRole('button', { name: 'a.txt', exact: true }).first().click();
  await page.getByRole('dialog').getByRole('button', { name: 'Edit', exact: true }).click();
  await holds(page, 'needle in a');

  await go(page, 'mercy', 'settings', 'claude');
  await page.getByRole('searchbox').fill('repo');
  await page.getByText('repo', { exact: true }).first().click();
  await page.getByRole('button', { name: 'Code', exact: true }).click();
  await expect(page.getByRole('treeitem', { name: /^a\.txt/ }).or(editor(page)).first()).toBeVisible({ timeout: 30_000 });

  await go(page, 'mercy', 'terminal');
  const id = await open(world, page, { folder: dir });
  await type(page, 'clear; echo sub/c.ts:3\n');
  await expect.poll(() => shown(world, id)).toContain('sub/c.ts:3');
  await page.waitForTimeout(1000);
  const [cols, lines] = tmux(world, ['display', '-p', '-t', `=${id}:`, '#{pane_width} #{pane_height}']).trim().split(' ').map(Number);
  const box = (await page.locator('.xterm-screen:visible').first().boundingBox())!;
  await page.locator('.xterm-screen:visible').first().click({ position: { x: (box.width / cols) * 3, y: box.height / lines / 2 } });
  await page.getByRole('button', { name: 'Open in the editor' }).click();
  await expect(page.locator('.cm-activeLine:visible').first()).toContainText('needle in c', { timeout: 30_000 });

  await write(page, '// saved here');
  await page.keyboard.press('Control+s');
  await expect.poll(() => readFileSync(join(dir, 'sub/c.ts'), 'utf8')).toContain('// saved here');
  await expect(page.getByText(/^Saved$/).first()).toBeVisible();
  const before = terminals(world);
  await page.getByRole('button', { name: /, Ctrl `$/ }).click();
  await expect(page.locator('.xterm-screen:visible').first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(1500);
  await type(page, 'git status --short\n');
  await expect.poll(() => terminals(world).some((one) => shown(world, one).includes(' M sub/c.ts'))).toBe(true);
  expect(terminals(world).length).toBeGreaterThanOrEqual(before.length);

  await write(page, '\n// not yet saved');
  writeFileSync(join(dir, 'sub/c.ts'), `${readFileSync(join(dir, 'sub/c.ts'), 'utf8')}// by the terminal\n`);
  await expect(page.getByText(/was changed on/).first()).toBeVisible({ timeout: 30_000 });
  // Saving blind is refused: in place of it both stand side by side, and nothing is written.
  await editor(page).click();
  await page.keyboard.press('Control+s');
  await expect(page.getByText(/green is yours/).first()).toBeVisible();
  await page.waitForTimeout(1500);
  expect(readFileSync(join(dir, 'sub/c.ts'), 'utf8')).not.toContain('not yet saved');
  expect(readFileSync(join(dir, 'sub/c.ts'), 'utf8')).toContain('// by the terminal');
  await page.getByRole('group', { name: 'c.ts: yours and that of mercy' }).getByRole('button', { name: 'Take mercy\'s' }).click();
  await holds(page, '// by the terminal');
});

test('unsaved text comes back, that of .env does not; search, tree, changes and difference agree with git', async ({ world }) => {
  const dir = repo(world);
  let page = await into(world);
  const drafts = () => page.evaluate(() => new Promise<string>((done) => {
    const asked = indexedDB.open('vpc-drafts-mercy');
    asked.onsuccess = () => {
      const names = [...asked.result.objectStoreNames];
      const all: unknown[] = [];
      if (!names.length) { done(''); return; }
      const reading = asked.result.transaction(names, 'readonly');
      for (const name of names) reading.objectStore(name).getAll().onsuccess = (event) => all.push((event.target as IDBRequest).result);
      reading.oncomplete = () => { asked.result.close(); done(JSON.stringify(all)); };
    };
  }));
  /** The page is closed, and another one is opened in the same browser, which is still unlocked. */
  const again = async (file: string) => {
    const next = await page.context().newPage();
    await next.goto(page.url());
    await page.close();
    page = next;
    await expect(page.getByText(/^Locks in /).first()).toBeVisible({ timeout: 30_000 });
    await openCode(page, join(dir, file));
  };
  await openCode(page, join(dir, 'a.txt'));
  await write(page, '// draft');
  await page.waitForTimeout(3500);
  expect(await drafts()).toContain('// draft');
  await openCode(page, join(dir, '.env'));
  await write(page, 'SECRET_LINE=1');
  await expect(page.getByText(/No draft/).first()).toBeVisible();
  await page.waitForTimeout(3500);
  expect(await drafts()).not.toContain('SECRET_LINE');
  await again('a.txt');
  await holds(page, '// draft');
  await openCode(page, join(dir, '.env'));
  await expect(page.locator('.cm-content:visible', { hasText: 'SECRET_LINE' })).toHaveCount(0);

  writeFileSync(join(dir, 'b.txt'), 'needle in b\nchanged below\n');
  await openCode(page, join(dir, 'sub/c.ts'));
  await side(page, 'Search');
  await page.getByLabel('Search in repo').fill('needle');
  await page.getByRole('button', { name: 'Search', exact: true }).last().click();
  const found = page.getByRole('listbox', { name: 'Found places' });
  await expect(page.getByText('3 lines in 3 files')).toBeVisible({ timeout: 30_000 });
  for (const file of ['a.txt', 'b.txt', 'c.ts']) await expect(found.getByText(file, { exact: true }).first()).toBeVisible();
  const third = found.getByRole('option').filter({ hasText: 'needle' }).nth(2);
  const text = (await third.innerText()).match(/needle in \w/)![0];
  await third.click();
  await expect(page.locator('.cm-activeLine:visible').first()).toContainText(text, { timeout: 30_000 });

  await side(page, 'Files');
  for (const name of ['a.txt', 'b.txt', 'sub', '.gitignore']) await expect(page.getByRole('treeitem', { name: new RegExp(`^${name.replace('.', '\\.')}`) }).first()).toBeVisible();
  await side(page, /^Changes/);
  const changes = page.getByRole('listbox', { name: 'Changes in repo' });
  const changed = execFileSync('git', ['-C', dir, 'status', '--porcelain']).toString().split('\n').filter(Boolean).map((line) => line.slice(3));
  for (const file of changed) await expect(changes.getByText(file.split('/').at(-1)!).first()).toBeVisible();
  await expect(page.getByRole('tab', { name: `Changes ${changed.length}` })).toBeVisible();
  await changes.getByRole('option', { name: /b\.txt/ }).click();
  await expect(page.locator('.cm-deletedChunk, .cm-mergeView, .cm-changedLine').first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText('changed below').first()).toBeVisible();
});
