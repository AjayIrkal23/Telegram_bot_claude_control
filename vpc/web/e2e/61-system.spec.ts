// Scenario 11 of tests.md 2, "System": services, processes and a restart, with what vpc-root would run.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, symlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { Page } from '@playwright/test';
import { since } from './pc/logs.ts';
import { confirm, expect, go, into, reload, test, type World } from './work/pc.ts';

/** The two questions of vpc-root before it changes a unit, so that the unit it is asked for is one that is there. */
const unit = (name: string) => [{ argv: ['systemctl', 'show'], out: `Id=${name}\nNames=${name}\nLoadState=loaded\n` }];
const asked = (name: string) => [
  ['systemctl', 'show', '-p', 'Id,Names,LoadState,Requires,Wants,BindsTo,Conflicts,ConflictedBy,Before,SuccessAction', '--', name],
  ['systemctl', 'show', '-p', 'Id,RequiredBy,RequisiteOf,BoundBy,ConsistsOf,PropagatesStopTo', '--', name, '*'],
];
const INHIBITORS = ['busctl', '--json=short', 'call', 'org.freedesktop.login1', '/org/freedesktop/login1',
  'org.freedesktop.login1.Manager', 'ListInhibitors'];
const REBOOT = ['systemctl', 'reboot', '--check-inhibitors=no'];
const IMPACT = { act: 'power.impact', args: {} };

async function service(page: Page, search: string, name: RegExp) {
  await go(page, 'mercy', 'settings', 'services');
  await page.getByRole('searchbox', { name: 'Search' }).fill(search);
  await page.getByRole('list', { name: 'Services' }).getByRole('button', { name }).first().click();
  return page.getByRole('dialog').first();
}
/** Closes the sheet of a unit, once what it asked over itself is gone. */
async function shut(page: Page) {
  await expect(page.getByRole('dialog')).toHaveCount(1);
  await page.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
}

test('a unit is restarted by its exact argv, a protected one asks for the PIN, and what would cut him off has no Stop', async ({ world }) => {
  const page = await into(world);
  const log = since(world);
  const button = (sheet: ReturnType<Page['getByRole']>, name: string) => sheet.getByRole('button', { name, exact: true });

  world.fixture('mercy', 'exec.json', unit('cups.service'));
  const cups = await service(page, 'cups', /^cups(\.service)? /);
  await button(cups, 'Restart').click();
  await page.getByRole('button', { name: 'Restart cups.service on mercy', exact: true }).click();
  const restarted = [...asked('cups.service'), ['systemctl', 'restart', '--', 'cups.service']];
  await expect.poll(log.ran).toEqual(restarted);
  await shut(page);

  world.fixture('mercy', 'exec.json', unit('gdm.service'));
  const gdm = await service(page, 'gdm', /^gdm(\.service)? /);
  const before = since(world);
  await button(gdm, 'Restart').click();
  await expect(page.getByRole('button', { name: /^Hold to restart gdm\.service/i })).toBeVisible();
  expect(before.ran()).toEqual([]);                                             // the sheet stands, nothing has run
  await confirm(world, page, () => before.ran().some((argv) => argv[1] === 'restart'));
  await expect.poll(before.ran).toEqual([...asked('gdm.service'), ['systemctl', 'restart', '--', 'gdm.service']]);
  await shut(page);

  const network = await service(page, 'NetworkManager', /^NetworkManager(\.service)? /);
  await expect(button(network, 'Stop')).toBeDisabled();
  await expect(button(network, 'Restart')).toBeEnabled();
  await shut(page);
  const manager = await service(page, 'user@', /^user@\d+(\.service)? /);
  await expect(button(manager, 'Stop')).toBeDisabled();
  await expect(button(manager, 'Restart')).toBeDisabled();
  expect(before.ran()).toHaveLength(3);
  expect(log.did()).toEqual([]);
});

test('a sleep that the test started ends through Processes', async ({ world }) => {
  const dir = mkdtempSync(join(tmpdir(), 'vpc-e2e-nap-'));
  const name = `vpcnap${process.pid % 100000}`;               // a name of our own: nothing else of this PC is touched
  symlinkSync('/bin/sleep', join(dir, name));
  const nap = spawn(join(dir, name), ['600'], { stdio: 'ignore' });
  try {
    const page = await into(world);
    const log = since(world);
    await go(page, 'mercy', 'settings', 'processes');
    await page.getByPlaceholder('Search').fill(name);
    await page.getByRole('list', { name: 'Programs' }).getByRole('button', { name: new RegExp(`^${name} `) }).click();
    const sheet = page.getByRole('dialog', { name, exact: true });
    await sheet.getByRole('button', { name: 'End', exact: true }).click();
    expect(nap.signalCode).toBeNull();                                          // asked first
    await page.getByRole('button', { name: `End ${name} (pid ${nap.pid}) on mercy`, exact: true }).click();
    await expect.poll(() => nap.signalCode).toBe('SIGTERM');
    await expect(sheet).toContainText('It has ended.');
    expect(log.ran()).toEqual([]);
    expect(log.did()).toEqual([]);
  } finally {
    if (nap.exitCode === null && nap.signalCode === null) nap.kill('SIGKILL');
    rmSync(dir, { recursive: true, force: true });
  }
});

/** The Power page, the choice of when, and the step behind Restart up to the sheet that asks. */
async function restart(page: Page, when?: string) {
  await go(page, 'mercy', 'settings', 'power');
  if (when) {
    await page.getByRole('button', { name: /^When / }).click();
    await page.getByRole('radio', { name: when, exact: true }).click();
  }
  await page.getByRole('button', { name: 'Restart mercy', exact: true }).click();
}
const region = (page: Page) => page.getByRole('region', { name: 'Restart or switch off mercy' });
const planned = (page: Page) => region(page).getByText(/^Restart at \d\d:\d\d/);
const sent = (world: World, argv: string[], log: ReturnType<typeof since>) => () =>
  log.ran().some((ran) => ran.join(' ') === argv.join(' '));

test('Restart mercy says its sentence, counts down, and Cancel stops it', async ({ world }) => {
  const page = await into(world);
  const log = since(world);
  await restart(page);
  await expect(page.getByRole('dialog', { name: 'Restart mercy in 10 seconds?' })).toBeVisible();
  expect(log.ran()).toEqual([]);
  await confirm(world, page, sent(world, INHIBITORS, log));

  const count = page.getByRole('status').filter({ hasText: /Restarting mercy in \d+ s/ });
  const left = async () => Number((await count.textContent())!.match(/in (\d+) s/)![1]);
  const first = await left();
  expect(first).toBeLessThanOrEqual(10);
  await expect.poll(left).toBeLessThan(first);
  await region(page).getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect(count).toHaveCount(0);
  await expect(planned(page)).toHaveCount(0);
  world.clock(15);                                                              // past the ten seconds
  await page.waitForTimeout(2500);                                              // the count looks every second
  expect(log.ran()).toEqual([INHIBITORS]);

  await restart(page);                                                          // without Cancel the same count runs out
  await confirm(world, page, () => log.ran().length >= 2);
  world.clock(15);
  await expect.poll(sent(world, REBOOT, log)).toBe(true);
  expect(log.did()).toEqual([IMPACT, IMPACT]);                                  // each question reads what it would end
});

test('a restart for 15 minutes later is still there with Cancel after a reload and in another browser', async ({ world }) => {
  const page = await into(world);
  const log = since(world);
  await restart(page, 'In 15 minutes');
  await expect(page.getByRole('dialog', { name: 'Restart mercy in 15 minutes?' })).toBeVisible();
  await confirm(world, page, sent(world, ['shutdown', '-r', '+15'], log));
  await expect.poll(log.ran).toEqual([INHIBITORS, ['shutdown', '-r', '+15']]);
  await expect(planned(page)).toBeVisible();

  await reload(page);
  await go(page, 'mercy', 'settings', 'power');
  await expect(planned(page)).toBeVisible();
  await expect(region(page).getByRole('button', { name: 'Cancel', exact: true })).toBeVisible();

  const other = await into(world);
  await go(other, 'mercy', 'settings', 'power');
  await expect(planned(other)).toBeVisible();
  await region(other).getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect.poll(log.ran).toEqual([INHIBITORS, ['shutdown', '-r', '+15'], ['shutdown', '-c']]);
  await expect(planned(other)).toHaveCount(0);
  await expect(planned(page)).toHaveCount(0);
  expect(log.did()).toEqual([IMPACT]);
});
