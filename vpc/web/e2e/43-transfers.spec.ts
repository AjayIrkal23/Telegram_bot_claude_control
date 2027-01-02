// Scenario 19 (tests.md 2): twelve files and a folder of three levels go to the PC over a line that is cut, paused, gone on
// with one of them cancelled; a name that is there is kept beside it; what another app shares arrives after the question;
// a folder comes back whole as a zip; the page Transfers shows it all after a reload.
import type { Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, folderOf, go, into, reload, sha256, test } from './work/pc.ts';

const PYTHON = join(import.meta.dirname, '../../.venv/bin/python');
const inZip = (path: string): Record<string, string> => JSON.parse(execFileSync(PYTHON, ['-c',
  'import hashlib,json,sys,zipfile\nz=zipfile.ZipFile(sys.argv[1])\n'
  + 'print(json.dumps({n: hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist() if not n.endswith("/")}))', path]).toString());
const onDisk = (path: string) => (existsSync(path) ? sha256(readFileSync(path)) : '');
const upward = async (page: Page, bytes: number) => {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Network.enable');
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: bytes });
};
const add = (page: Page) => page.getByRole('button', { name: 'Add files or a folder', exact: true }).click();

test('files both ways over a line that is cut, paused and cancelled, shared from outside, and back as a zip', async ({ world, home }) => {
  const box = join(folderOf(world), 'box');
  const tree = join(folderOf(world), 'from', 'tree');
  mkdirSync(join(box), { recursive: true });
  mkdirSync(join(tree, 'one', 'two'), { recursive: true });
  mkdirSync(join(home, 'Downloads'));
  const inside: Record<string, Buffer> = { 'top.txt': randomBytes(2000), 'one/mid.txt': randomBytes(3000), 'one/two/deep.bin': randomBytes(200_000) };
  for (const [rel, data] of Object.entries(inside)) writeFileSync(join(tree, rel), data);
  const files = Array.from({ length: 12 }, (_, i) => ({ name: `f${String(i + 1).padStart(2, '0')}.bin`, mimeType: 'application/octet-stream', buffer: randomBytes(500_000) }));
  writeFileSync(join(box, 'f01.bin'), 'what was there');

  const page = await into(world);
  await go(page, 'mercy', 'files', 'at', box);
  await upward(page, 700_000);
  await add(page);
  await page.getByLabel('Files to send').setInputFiles(files);
  await page.getByRole('dialog', { name: /f01\.bin is there already/ }).getByRole('button', { name: 'Keep both' }).click();
  await add(page);
  await page.getByLabel('A folder to send').setInputFiles(tree);

  await go(page, 'mercy', 'files', 'transfers');
  await expect.poll(() => files.filter(({ name }) => existsSync(join(box, name))).length, { timeout: 60_000 }).toBeGreaterThan(1);
  await world.restartFront();                                    // the line is cut in the middle
  await page.getByRole('button', { name: 'Pause all' }).click();
  await page.waitForTimeout(1500);
  const arrived = () => files.filter(({ name }) => onDisk(join(box, name === 'f01.bin' ? 'f01 (2).bin' : name)) !== '').length;
  const stood = arrived();
  expect(stood).toBeLessThan(files.length);
  await page.waitForTimeout(2500);
  expect(arrived()).toBe(stood);                                 // paused is paused
  const stop = page.getByRole('button', { name: /^Stop f\d\d\.bin$/ }).last();
  const cancelled = (await stop.getAttribute('aria-label'))!.slice('Stop '.length);
  await stop.click();
  await page.getByRole('button', { name: 'Go on', exact: true }).click();
  await upward(page, -1);

  for (const { name, buffer } of files.filter(({ name }) => name !== cancelled)) {
    await expect.poll(() => onDisk(join(box, name === 'f01.bin' ? 'f01 (2).bin' : name)), { timeout: 90_000 }).toBe(sha256(buffer));
  }
  for (const [rel, data] of Object.entries(inside)) await expect.poll(() => onDisk(join(box, 'tree', rel)), { timeout: 60_000 }).toBe(sha256(data));
  expect(readFileSync(join(box, 'f01.bin'), 'utf8')).toBe('what was there');
  expect(existsSync(join(box, cancelled))).toBe(false);

  await go(page, 'mercy', 'files', 'at', box);
  await page.getByRole('checkbox', { name: 'Select tree' }).first().click();
  const [zip] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Download', exact: true }).click()]);
  const came = inZip((await zip.path())!);
  for (const [rel, data] of Object.entries(inside)) expect(Object.entries(came).find(([name]) => name.endsWith(rel))?.[1]).toBe(sha256(data));
  expect(Object.keys(came)).toHaveLength(Object.keys(inside).length);
  await page.getByRole('button', { name: 'Select nothing' }).click();

  // Another app shares two files: they wait in the browser until he has said where to.
  // The app's own pages may post no form (form-action 'none'), so it comes from a page outside, as a share of the system does.
  await page.evaluate(async () => { await navigator.serviceWorker.ready; });
  const outside = await page.context().newPage();
  await outside.setContent(`<form method="post" enctype="multipart/form-data" action="${new URL('/share', page.url())}"><input type="file" name="files" multiple></form>`);
  await outside.locator('input').setInputFiles(['shared one', 'shared two'].map((text) => ({ name: `${text}.txt`, mimeType: 'text/plain', buffer: Buffer.from(text) })));
  await outside.evaluate(() => document.querySelector('form')!.submit());
  await expect(outside.getByRole('heading', { name: 'Send 2 files' })).toBeVisible({ timeout: 30_000 });
  const places = [box, join(home, 'Downloads'), home];
  const at = (name: string) => places.map((place) => onDisk(join(place, name))).find(Boolean) ?? '';
  expect(at('shared one.txt')).toBe('');
  const send = outside.getByRole('button', { name: /^Send to .* on mercy$/ });
  const locked = outside.getByRole('button', { name: 'Unlock mercy', exact: true }).first();
  await expect(send.or(locked).first()).toBeVisible({ timeout: 30_000 });
  if (!await send.isVisible()) { await locked.click(); await world.unlock(outside); }
  await send.click();
  for (const text of ['shared one', 'shared two']) await expect.poll(() => at(`${text}.txt`), { timeout: 60_000 }).toBe(sha256(Buffer.from(text)));

  await go(outside, 'mercy', 'files', 'transfers');
  await reload(outside);
  // What the PC noted: the files of one go and one folder stand as one line, the cancelled one is not counted.
  for (const line of ['11 files', '2 files', 'deep.bin', 'mid.txt', 'top.txt', 'tree.zip']) {
    await expect(outside.getByRole('main').getByText(line, { exact: true }).first()).toBeVisible({ timeout: 30_000 });
  }
});
