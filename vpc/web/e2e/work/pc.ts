// What scenarios 4, 5, 18, 19, 20, 22 and 23 share (tests.md 2): a home folder of their own, so that nothing of this PC's
// home is read, with the fake `claude` and `gh` of the tests in its PATH; one PC unless a test asks for more; and the
// steps every one of them begins with.
import type { Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect, type Size, test as base, type World } from '../world.ts';

export { expect };
export type { World };

const CHANGED = ['HOME', 'SHELL', 'PATH', 'GOCACHE', 'GOPATH', 'GOMODCACHE'];

export const test = base.extend<{ home: string }>({
  pcs: [['mercy'], { option: true }],
  // Set before the stack is started (an automatic fixture comes first): everything of it sees this home and no other.
  home: [async ({}, use) => {
    const go = JSON.parse(execFileSync('go', ['env', '-json', 'GOCACHE', 'GOPATH', 'GOMODCACHE']).toString()) as object;
    const home = mkdtempSync(join(tmpdir(), 'vpc-e2e-home-'));
    const bin = join(home, '.local/bin');
    mkdirSync(bin, { recursive: true });
    for (const name of ['claude', 'gh']) symlinkSync(join(import.meta.dirname, '../../../tests/data/claude/bin', name), join(bin, name));
    writeFileSync(join(home, '.bash_profile'), `export PATH="${bin}:$PATH"\n. "$HOME/.bashrc"\n`);
    writeFileSync(join(home, '.bashrc'), "PS1='$ '\n");
    const before = CHANGED.map((name) => [name, process.env[name]] as const);
    Object.assign(process.env, go, { HOME: home, SHELL: '/bin/bash', PATH: `${bin}:${process.env.PATH}` });
    await use(home);
    for (const [name, value] of before) {
      if (value === undefined) delete process.env[name];
      else process.env[name] = value;
    }
    rmSync(home, { recursive: true, force: true });
  }, { auto: true }],
});

export const sha256 = (data: Buffer) => createHash('sha256').update(data).digest('hex');
export const folderOf = (world: World, pc = 'mercy') => world.about.pcs[pc].dir;

/** To a page of the app by its path, as a tap on the way there would. */
export const go = (page: Page, ...path: string[]) => page.evaluate((to) => {
  const state = { path: to, depth: 1 };
  history.pushState(state, '');
  dispatchEvent(new PopStateEvent('popstate', { state }));
}, path);

/** A browser of its own, paired by code and unlocked. */
export async function into(world: World, pc = 'mercy', size: Size = 'desk'): Promise<Page> {
  const page = await world.open(pc, { size });
  await world.pairByCode(page, pc);
  await page.getByRole('button', { name: `Unlock ${pc}`, exact: true }).first().click();
  await world.unlock(page);
  return page;
}

/** The sheet of a step that asks first: he types the PC's name in place of holding, and the PIN if it is asked for. */
export async function confirm(world: World, page: Page, done: () => Promise<boolean> | boolean, pc = 'mercy') {
  const typed = page.getByRole('dialog').filter({ hasText: `or type ${pc} and press Enter` }).getByRole('textbox');
  await typed.fill(pc);
  await typed.press('Enter');
  const proof = page.getByRole('dialog').filter({ hasText: 'for this one step' });
  await expect.poll(async () => await done() || await proof.isVisible()).toBe(true);
  if (!await proof.isVisible()) return;
  for (const digit of world.about.pin) await proof.getByRole('button', { name: digit, exact: true }).click();
  await proof.locator('[data-kind="primary"]').click();                    // it says the deed: "Restart mercy"
  await expect.poll(done).toBe(true);
}

/** After the programs of the PC started anew: every page is locked, and asks. */
export async function unlockAgain(world: World, page: Page, pc = 'mercy') {
  const sheet = page.getByRole('dialog', { name: `Unlock ${pc}` });
  const button = page.getByRole('button', { name: `Unlock ${pc}`, exact: true }).first();
  await expect(sheet.or(button).first()).toBeVisible({ timeout: 30_000 });
  if (!await sheet.isVisible()) await button.click();
  await world.unlock(page);
}

/** The page loaded anew, as after a tab that was thrown away: the unlock of the browser goes on, so nothing is asked. */
export async function reload(page: Page) {
  await page.reload();
  await expect(page.getByText(/^Locks in /).or(page.getByRole('navigation').first()).first()).toBeVisible();
}

/** The tmux of a PC's terminals: its own socket in its folder, never one of this PC. */
export function tmux(world: World, args: string[], { pc = 'mercy', root = false } = {}): string {
  const socket = join(folderOf(world, pc), root ? 'root' : 'agent', 'term.sock');
  return execFileSync('tmux', ['-S', socket, ...args], { env: { ...process.env, TMUX: '' } }).toString();
}

export const terminals = (world: World, at: { pc?: string; root?: boolean } = {}) => {
  try {
    return tmux(world, ['ls', '-F', '#{session_name}'], at).split('\n').filter(Boolean);
  } catch {
    return [];                                    // no server yet
  }
};

/** What a terminal shows, with its history. */
export const shown = (world: World, id: string, at: { pc?: string; root?: boolean } = {}) =>
  tmux(world, ['capture-pane', '-p', '-J', '-S', '-', '-t', `=${id}:`], at);

/** A new terminal from the page, in `folder` or the home folder; its id on the PC. */
export async function open(world: World, page: Page, { pc = 'mercy', folder = '', title = '' } = {}): Promise<string> {
  const before = terminals(world, { pc });
  await page.getByRole('button', { name: 'New terminal', exact: true }).first().click();
  const sheet = page.getByRole('dialog', { name: /^New terminal/ });
  if (folder) await sheet.getByLabel('Folder').fill(folder);
  if (title) await sheet.getByLabel('Name').fill(title);
  await sheet.getByRole('button', { name: /^Open( in .*)?$/ }).click();
  await expect.poll(() => terminals(world, { pc }).length).toBe(before.length + 1);
  return terminals(world, { pc }).find((id) => !before.includes(id))!;
}

/** Keys into the terminal that is in front (the `nth` one when two are side by side). */
export async function type(page: Page, words: string, nth = 0) {
  const screen = page.locator('.xterm-screen:visible').nth(nth);
  await screen.click();
  await page.keyboard.type(words, { delay: 5 });
}
