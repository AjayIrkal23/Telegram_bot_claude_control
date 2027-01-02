// Scenario 5 (tests.md 2): files as yourself and as root. 5 MB go up over a line that is cut on the way, come down again
// with the same SHA-256; a search and the sizes of a folder show their rows; a name that leaves the folder is refused.
import type { Page } from '@playwright/test';
import { randomBytes } from 'node:crypto';
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, folderOf, go, into, sha256, test, type World } from './work/pc.ts';

const FIVE = 5 << 20;

/** `bytes` a second upwards, or as fast as it goes. */
async function upward(page: Page, bytes: number) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Network.enable');
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: bytes });
}

async function send(page: Page, name: string, buffer: Buffer) {
  await page.getByRole('button', { name: 'Add files or a folder', exact: true }).click();
  await page.getByLabel('Files to send').setInputFiles({ name, mimeType: 'application/octet-stream', buffer });
}

async function download(page: Page, name: string): Promise<Buffer> {
  await page.getByRole('checkbox', { name: `Select ${name}` }).first().click();
  const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Download', exact: true }).click()]);
  const data = readFileSync((await file.path())!);
  await page.getByRole('button', { name: 'Select nothing' }).click();
  return data;
}

const onDisk = (path: string) => (existsSync(path) ? sha256(readFileSync(path)) : '');

function folder(world: World) {
  const there = join(folderOf(world), 'work files');
  mkdirSync(join(there, 'sub', 'deeper'), { recursive: true });
  writeFileSync(join(there, 'sub', 'needle one.txt'), 'x'.repeat(1000));
  writeFileSync(join(there, 'sub', 'deeper', 'other.txt'), 'y'.repeat(200_000));
  return there;
}

test('files as yourself: up over a cut line and down the same, search, sizes, no way out', async ({ world }) => {
  const there = folder(world);
  const page = await into(world);
  await go(page, 'mercy', 'files', 'at', there);
  const data = randomBytes(FIVE);
  await upward(page, 1 << 20);
  await send(page, 'five.bin', data);
  await expect.poll(() => readdirSync(there).some((name) => name.startsWith('.five.bin.') && name.endsWith('.vpc-part'))).toBe(true);
  await page.waitForTimeout(1500);                              // a part of it is over
  expect(existsSync(join(there, 'five.bin'))).toBe(false);      // nothing half has the name
  await world.restartFront();                                   // the line is cut
  await upward(page, -1);
  await expect.poll(() => onDisk(join(there, 'five.bin')), { timeout: 60_000 }).toBe(sha256(data));
  await expect(page.getByRole('button', { name: 'five.bin', exact: true })).toBeVisible({ timeout: 30_000 });
  expect(sha256(await download(page, 'five.bin'))).toBe(sha256(data));

  await page.getByRole('button', { name: 'Search here', exact: true }).click();
  await page.getByRole('searchbox').fill('needle');
  await page.getByRole('button', { name: 'Start the search', exact: true }).click();
  await expect(page.getByRole('list', { name: 'Found' })).toContainText('needle one.txt');
  await page.getByRole('button', { name: 'Back to the folder', exact: true }).click();

  await page.getByRole('button', { name: 'More about this folder', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Folder sizes' }).click();
  await expect(page.getByText('sub', { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/20\d KB|19\d KB/).first()).toBeVisible();
  await page.getByRole('button', { name: 'Back to the folder', exact: true }).click();

  await page.getByRole('button', { name: 'Add files or a folder', exact: true }).click();
  await page.getByRole('button', { name: 'New folder', exact: true }).click();
  await page.getByRole('dialog').getByRole('textbox').fill('../x');
  await page.getByRole('dialog').getByRole('textbox').press('Enter');
  await expect(page.getByRole('dialog').getByText('mercy does not take that name.')).toBeVisible();
  expect(existsSync(join(there, '..', 'x'))).toBe(false);
});

test('files as root: up and down with the same SHA-256, nothing half under the name', async ({ world }) => {
  const there = folder(world);
  const page = await into(world);
  await go(page, 'mercy', 'files', 'root', there);
  const data = randomBytes(FIVE);
  await upward(page, 2 << 20);
  await send(page, 'root.bin', data);
  await page.waitForTimeout(1000);
  expect(existsSync(join(there, 'root.bin'))).toBe(false);
  await expect.poll(() => onDisk(join(there, 'root.bin')), { timeout: 60_000 }).toBe(sha256(data));
  await upward(page, -1);
  await expect(page.getByRole('button', { name: 'root.bin', exact: true })).toBeVisible({ timeout: 30_000 });
  expect(sha256(await download(page, 'root.bin'))).toBe(sha256(data));
});
