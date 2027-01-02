// Scenario 29 (tests.md 2): what changes between joined PCs. A new token, a PC that is off and comes back, an older
// version beside a newer one and the installer, a shared PC that says only he uses it now, one that was uninstalled, and
// a newer build installed while the page is open.
import { execFileSync } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import { cpSync, mkdirSync, readdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { basename, join } from 'node:path';
import { proven } from './app/steps.ts';
import { NEWER, NEWS } from './pcs/newer.config.ts';
import { connect, yourPcs } from './pcs/steps.ts';
import { expect, go, into, test, type World } from './work/pc.ts';

test.use({ pcs: ['mercy', 'girni'], joined: true });

const TOKEN = '99:the-new-token-of-scenario-29';
/** What the PC writes into the folder of its page, so a new build leaves it there. */
const KEPT = ['config.json', 'manifest.webmanifest'];
const sha256 = (path: string) => createHash('sha256').update(readFileSync(path)).digest('hex');
const read = (path: string) => readFileSync(path, 'utf8');
/** Some keys of a settings file of a PC get other values. */
const settings = (world: World, pc: string, file: string, change: object) => {
  const path = join(world.about.pcs[pc].dir, file);
  writeFileSync(path, JSON.stringify({ ...JSON.parse(read(path)) as object, ...change }));
};

test('a new token is set on each PC that he reaches; one that is off keeps the old one, and the page says so', async ({ world }) => {
  const page = await into(world);
  await connect(world, page, ['girni']);
  await world.off('girni');
  await yourPcs(page);
  await expect(page.getByRole('button', { name: /^girni\b.*not reached/ })).toBeVisible({ timeout: 30_000 });
  await page.getByRole('button', { name: 'New token', exact: true }).click();
  const sheet = page.getByRole('dialog', { name: 'New token' });
  await sheet.getByLabel('Token of the bot').fill(TOKEN);
  await sheet.getByRole('button', { name: 'Check', exact: true }).click();
  await expect(sheet.getByText('✓ @testbot, the same bot')).toBeVisible();
  await expect(sheet.getByRole('checkbox', { name: 'girni · still has the old token' })).toBeDisabled();
  await sheet.getByRole('checkbox', { name: 'mercy' }).setChecked(true);
  await sheet.getByRole('button', { name: 'Set it', exact: true }).click();
  await proven(world, page, () => sheet.getByText('mercy: has the new token').isVisible(), 1);
  expect(world.exec('mercy')).toContainEqual(['systemctl', 'restart', 'claude-rc-bot']);
  const mercy = world.about.pcs.mercy.dir;
  for (const file of ['bot.env', 'root/home/.config/claude-rc-bot/bot.env']) expect(read(join(mercy, file))).toContain(TOKEN);
  expect(read(join(world.about.pcs.girni.dir, 'bot.env'))).not.toContain(TOKEN);
});

test('a PC that goes off and comes back, an older version beside a newer one, and the installer that is downloaded as it is', async ({ world }) => {
  const release = join(world.about.pcs.mercy.dir, 'release');
  mkdirSync(release, { recursive: true });
  const file = join(release, 'docketrun-assist_2026-12-25.1_amd64.deb');
  writeFileSync(file, randomBytes(3 * 1024 * 1024));
  const page = await into(world);
  await connect(world, page, ['girni']);
  await yourPcs(page);
  const row = page.getByRole('button', { name: /^girni / });             // its mark in the navigation is the name alone
  await expect(row).toContainText('● connected', { timeout: 30_000 });
  await world.off('girni');
  await expect(row).toContainText('not reached', { timeout: 30_000 });
  await world.on('girni');
  await expect(row).toContainText('● connected', { timeout: 30_000 });

  settings(world, 'girni', 'page.json', { build: '2026-12-01.1' });          // as before its update
  await world.restartFront();                                              // the link says it at the next connection
  await expect(row).toContainText('version 2026-12-01.1', { timeout: 30_000 });
  await row.click();
  const sheet = page.getByRole('dialog', { name: 'girni' });
  await expect(sheet.getByText(/^girni has version 2026-12-01\.1\. This PC has /)).toBeVisible();
  await expect(sheet.getByText(sha256(file))).toBeVisible();
  const [download] = await Promise.all([page.waitForEvent('download'), sheet.getByRole('button', { name: 'Download the installer', exact: true }).click()]);
  expect(sha256(await download.path())).toBe(sha256(file));
});

test('a shared PC that says only he uses it now opens nothing by itself, and one that was uninstalled is shown as such', async ({ world }) => {
  const page = await into(world);
  await connect(world, page, ['girni']);
  /** girni says of itself that it is shared, or not, from its next start on. */
  const says = async (shared: boolean) => {
    await world.off('girni');
    for (const file of ['root.json', 'agent.json']) settings(world, 'girni', file, { shared });
    await world.on('girni');
  };
  await yourPcs(page);
  const row = page.getByRole('button', { name: /^girni / });
  const claim = page.getByText('girni says that only you use it now. Is that right?');
  await says(false);
  await expect(claim).toBeVisible({ timeout: 30_000 });
  await expect(row).toContainText('shared');                    // its word alone changes nothing
  await page.getByRole('button', { name: 'No', exact: true }).click();
  await proven(world, page, async () => await claim.count() === 0);
  await expect(row).toContainText('shared');

  await says(true);
  await says(false);                                            // a new word: it is asked once more
  await expect(claim).toBeVisible({ timeout: 30_000 });
  await page.getByRole('button', { name: 'Yes', exact: true }).click();
  await proven(world, page, async () => await claim.count() === 0);
  await expect(row).toContainText('yours alone', { timeout: 30_000 });

  await world.admin('girni', 'leave', { purge: false });         // as `apt remove` does it
  await expect(row).toContainText('not installed at the moment', { timeout: 30_000 });
});

test.describe('a newer version is installed while the page is open', () => {
  test.use({ pcs: ['mercy'], joined: false });

  test('the dialog says what is new, a part that was not loaded yet offers to load again, and then the newer page runs', async ({ world }) => {
    const web = join(world.about.pcs.mercy.dir, 'web');
    const next = `${web}.next`;
    const root = join(import.meta.dirname, '..');
    execFileSync(join(root, 'node_modules/.bin/vite'), ['build', '--bypass-lock', '--config', join(root, 'e2e/pcs/newer.config.ts'), '--outDir', next, '--logLevel', 'warn'], { cwd: root, stdio: 'inherit' });
    const page = await into(world);
    await go(page);

    // As the installer does it: the files of the page are the new ones, and the page file says their number. The folder
    // itself stays, as the door holds it open.
    mkdirSync(`${web}.before`);
    for (const name of readdirSync(web).filter((one) => !KEPT.includes(one))) renameSync(join(web, name), join(`${web}.before`, name));
    cpSync(next, web, { recursive: true, filter: (from) => !KEPT.includes(basename(from)) });
    const config = JSON.parse(read(join(web, 'config.json'))) as { changes?: object[] };
    writeFileSync(join(web, 'config.json'), JSON.stringify({ ...config, build: NEWER, changes: [{ build: NEWER, what: [NEWS] }, ...config.changes ?? []] }));
    await world.restartFront();                                             // a new connection looks for a new version

    const dialog = page.getByRole('dialog', { name: 'New version of Docketrun Assist' });
    await expect(dialog).toContainText(NEWS, { timeout: 30_000 });
    // By the keyboard: the sheet drops a press that comes in the moment in which it opens.
    await dialog.getByRole('button', { name: 'Later', exact: true }).press('Enter');
    await expect(dialog).toHaveCount(0);                                    // closing it is a step back in the history
    await go(page, 'mercy', 'terminal');                                    // its file was not loaded yet, and is gone
    await expect(page.getByText('Docketrun Assist is newer now. Load it again.')).toBeVisible();
    await page.getByRole('button', { name: 'Load it again', exact: true }).click();
    await expect(page.getByRole('button', { name: 'New terminal', exact: true }).first()).toBeVisible();
    await expect(dialog).toHaveCount(0);
  });
});
