// Scenario 18 (tests.md 2): with the fake `claude` and `gh` of the tests on a tmux socket of their own. A project is
// found and started, the chat's program lists the same session, it lives on when the agent ends, a resumed chat opens
// as a terminal, Stop asks first; the Claude login with a wrong and a right code, which stands in no log; GitHub.
import type { Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { basename, dirname, join } from 'node:path';
import { expect, folderOf, go, into, test, unlockAgain, type World } from './work/pc.ts';

const REPO = join(import.meta.dirname, '../../..');
const CHAT = '11111111-2222-3333-4444-555555555555';
const socket = (world: World) => `vpce-${basename(dirname(folderOf(world)))}-mercy`;
const sessions = (world: World) => {
  try {
    return execFileSync('tmux', ['-L', socket(world), 'ls', '-F', '#{session_name}'], { env: { ...process.env, TMUX: '' } }).toString().split('\n').filter(Boolean);
  } catch {
    return [];
  }
};
/** What the bot's `[▶ Running]` asks its own program (agent.py), with this PC's socket and home. */
const chats = (world: World) => execFileSync(join(REPO, 'vpc/.venv/bin/python'), [join(REPO, 'agent.py')],
  { input: JSON.stringify({ op: 'running', args: {} }), env: { ...process.env, CLAUDE_RC_SOCKET: socket(world) }, cwd: REPO }).toString();
/** The sheet of a step that asks for one tap. */
const yes = (page: Page, name: RegExp) => page.getByRole('dialog').getByRole('button', { name }).first().click();

function project(world: World, home: string): string {
  const there = join(folderOf(world), 'e2e-project');
  mkdirSync(there, { recursive: true });
  const kept = join(home, '.claude/projects', there.replace(/[^A-Za-z0-9]/g, '-'));
  mkdirSync(kept, { recursive: true });
  writeFileSync(join(kept, `${CHAT}.jsonl`), `${JSON.stringify({ type: 'user', cwd: there, message: { content: 'the chat of yesterday' } })}\n`);
  // What would change his PC is answered by fixtures in the other scenarios; here the fake programs run.
  for (const id of ['claude.open', 'claude.stop', 'claude.clear', 'claude.login', 'claude.login_code', 'github.login']) world.fixture('mercy', `acts/${id}.json`);
  return there;
}

test('a session is found, started, seen by the chat, outlives the agent, resumes and is stopped', async ({ world, home }) => {
  project(world, home);
  const page = await into(world);
  await go(page, 'mercy', 'settings', 'claude');
  await page.getByRole('searchbox').fill('e2e-proj');
  await page.getByText('e2e-project', { exact: true }).first().click();
  await page.getByRole('button', { name: 'New session', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Open in Claude' }).first()).toBeVisible({ timeout: 40_000 });
  await expect(page.getByText(/Continue at https:\/\/claude\.ai\/code\?environment=env_\d+/).first()).toBeVisible();
  expect(sessions(world)).toEqual(['rc-e2e-project']);
  expect(chats(world)).toContain('e2e-project');

  await world.off('mercy');
  expect(sessions(world)).toEqual(['rc-e2e-project']);           // the agent has ended, the session lives
  await world.on('mercy');
  await page.reload();
  await unlockAgain(world, page);

  await go(page, 'mercy', 'settings', 'claude');
  await page.getByText('e2e-project', { exact: true }).first().click();
  await page.getByRole('button', { name: 'Stop', exact: true }).click();
  await yes(page, /^Stop/);
  await expect.poll(() => sessions(world), { timeout: 90_000 }).toEqual([]);

  // Stopped, the page takes him back to the list; a tap before that is undone by it.
  await expect(page.getByText(/^Choose a project to start Claude/)).toBeVisible({ timeout: 40_000 });
  await page.getByText('e2e-project', { exact: true }).first().click();
  await page.getByText('the chat of yesterday').click({ timeout: 30_000 });
  await expect(page.getByText(/session_RESUMED/).first()).toBeVisible({ timeout: 40_000 });
  expect(readFileSync(join(home, 'fake/ran'), 'utf8')).toContain(`--resume ${CHAT}`);
  await page.getByRole('button', { name: /^Open in terminal$/i }).click();
  await page.getByRole('button', { name: 'History', exact: true }).click();
  await expect(page.getByRole('log')).toContainText('/remote-control is active');
});

test('the Claude login takes the right code and no other, and keeps it out of every log; GitHub changes by itself', async ({ world, home }) => {
  project(world, home);
  const page = await into(world);
  const start = async () => {
    await page.getByRole('button', { name: /^(Another account|Log in|Start again)$/ }).first().click();
    const email = page.getByLabel('Email of the account');
    if (await email.isVisible()) {
      await email.fill('someone@example.org');
      await page.getByRole('button', { name: 'Next', exact: true }).click();
    }
    await yes(page, /^(?!Cancel|Close)/);
    await expect(page.getByRole('button', { name: 'Open the sign-in page' })).toBeVisible({ timeout: 40_000 });
  };
  const give = async (code: string) => {
    await page.getByLabel('Enter the code that the page shows').fill(code);
    await page.getByRole('button', { name: 'Log in', exact: true }).last().click();
  };
  await go(page, 'mercy', 'settings', 'claude', 'claude');
  await start();
  await give('-wrong-code-000000#state-1-0123456789');          // shaped like one, and not the one
  await expect(page.getByText(/OAuth error: invalid code/).first()).toBeVisible({ timeout: 40_000 });
  expect(existsSync(join(home, '.claude.json')) && readFileSync(join(home, '.claude.json'), 'utf8').includes('someone@')).toBe(false);
  await start();
  const good = '-good-code-2-abcdef#state-2-0123456789';
  await give(good);
  await expect.poll(() => (existsSync(join(home, '.claude.json')) ? readFileSync(join(home, '.claude.json'), 'utf8') : ''), { timeout: 40_000 }).toContain('someone@example.org');
  await expect(page.getByText('someone@example.org').first()).toBeVisible({ timeout: 30_000 });
  const logs = await world.logs() + readFileSync(join(folderOf(world), 'root/log', `audit-${new Date().toISOString().slice(0, 7)}.log`), 'utf8');
  expect(logs).toContain('claude.login_code');
  expect(logs).not.toContain('good-code');

  await go(page, 'mercy', 'settings', 'claude', 'github');
  await page.getByRole('button', { name: /^(Log in|Connect)/ }).first().click();
  const ask = page.getByRole('dialog').getByRole('button', { name: /^(?!Cancel|Close)/ }).first();
  if (await ask.isVisible()) await ask.click();
  await expect(page.getByText('AB12-0001').first()).toBeVisible({ timeout: 40_000 });
  writeFileSync(join(home, 'fake/gh-entered'), 'ok');
  await expect(page.getByText(/octo/).first()).toBeVisible({ timeout: 40_000 });
  await expect(page.getByText('AB12-0001')).toHaveCount(0);
});
