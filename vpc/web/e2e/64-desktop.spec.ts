// Scenario 14 of tests.md 2, "Desktop and settings". The settings are the real GNOME schemas of this PC, kept in a
// keyfile of the test's own folder (GSETTINGS_BACKEND=keyfile): the desktop of this PC is not touched.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { Page } from '@playwright/test';
import * as desktop from '../src/areas/desktop/scene-data.mjs';
import { yes } from './pc/ask.ts';
import { since } from './pc/logs.ts';
import { expect, folderOf, go, into, reload, test, type World } from './work/pc.ts';

const stored = (world: World) => () => readFileSync(join(folderOf(world), 'config/glib-2.0/settings/keyfile'), 'utf8');
const settings = (page: Page, panel: string) => go(page, 'mercy', 'settings', panel);
const row = (page: Page, label: string) => page.getByRole('button', { name: new RegExp(`^${label} `) });

test('a toggle, a choice, a slider and a list are changed, and still are after a reload', async ({ world }) => {
  const page = await into(world);
  await settings(page, 'accessibility');
  const motion = page.getByRole('switch', { name: 'Animations', exact: true });
  await expect(motion).toBeChecked();
  await motion.click();
  await expect(motion).not.toBeChecked();

  await settings(page, 'appearance');
  await row(page, 'Style').click();
  await page.getByRole('radio', { name: 'Dark', exact: true }).click();
  await expect(row(page, 'Style')).toHaveAccessibleName(/^Style Dark/);

  await settings(page, 'mouse');
  const speed = page.getByRole('slider', { name: 'Pointer speed', exact: true });
  const before = Number(await speed.inputValue());
  await speed.press('ArrowRight');
  await expect.poll(async () => Number(await speed.inputValue())).toBeGreaterThan(before);
  const faster = await speed.inputValue();

  await settings(page, 'keyboard');
  await row(page, 'Keyboard layouts').click();
  const list = page.getByRole('dialog', { name: 'Keyboard layouts' });
  await list.getByRole('button', { name: 'English (US)', exact: true }).press('Enter');
  await list.getByRole('button', { name: 'Save', exact: true }).press('Enter');
  await yes(page, /Change Keyboard layouts on mercy/);                          // this one asks first
  await expect(row(page, 'Keyboard layouts')).toHaveAccessibleName(/English \(US\)/);
  await expect.poll(stored(world)).toContain("'us'");

  await reload(page);
  await settings(page, 'accessibility');
  await expect(motion).not.toBeChecked();
  await settings(page, 'appearance');
  await expect(row(page, 'Style')).toHaveAccessibleName(/^Style Dark/);
  await settings(page, 'mouse');
  await expect(speed).toHaveValue(faster);
  await settings(page, 'keyboard');
  await expect(row(page, 'Keyboard layouts')).toHaveAccessibleName(/English \(US\)/);
});

test('text size goes back without Keep and stays after Keep, on the same connection', async ({ world }) => {
  const page = await into(world);
  await settings(page, 'accessibility');
  const size = page.getByRole('textbox', { name: 'Text size', exact: true });
  await expect(size).toHaveValue('1');
  let opened = 0;
  page.on('websocket', () => { opened += 1; });
  const keep = page.getByRole('button', { name: 'Keep on mercy', exact: true });

  await size.fill('1.25');
  await size.press('Enter');
  await expect(keep).toBeVisible();
  await expect.poll(stored(world)).toContain('text-scaling-factor=1.25');
  world.clock(61);                                                              // he says nothing for a minute
  await expect(keep).toHaveCount(0);
  await expect(size).toHaveValue('1');
  await expect.poll(stored(world)).not.toContain('text-scaling-factor=1.25');

  await size.fill('1.25');
  await size.press('Enter');
  await keep.click();
  await expect(keep).toHaveCount(0);
  world.clock(61);
  await page.waitForTimeout(2500);                                              // the change would have gone back by now
  await expect(size).toHaveValue('1.25');
  await expect.poll(stored(world)).toContain('text-scaling-factor=1.25');
  expect(opened).toBe(0);
});

test('a row with an action runs it, a permission is taken away, a window is closed', async ({ world }) => {
  world.fixture('mercy', 'acts/apps.permissions.json', desktop.permissions);
  const page = await into(world);
  const log = since(world);
  const long = desktop.apps.rows[0]!.name;

  const forwarded = { act: 'notify.forward', args: { on: true } };
  await settings(page, 'notifications');
  await page.getByRole('switch', { name: 'Send notifications to your chat' }).click();
  await yes(page, /notifications to your chat/);
  await expect.poll(log.did).toEqual([forwarded]);

  const read = { act: 'apps.permissions', args: { id: desktop.apps.rows[0]!.id } };
  const taken = { act: 'apps.permission', args: { app: 'org.example.app0', table: 'background', id: 'background', allow: false } };
  await settings(page, 'apps');
  await page.getByRole('list', { name: 'Apps' }).getByRole('button').first().click();
  const sheet = page.getByRole('dialog', { name: long });
  await expect(sheet.getByRole('switch', { name: 'Run in the background' })).toBeChecked();
  await expect(sheet.getByRole('switch', { name: 'Camera' })).not.toBeChecked();
  await sheet.getByRole('switch', { name: 'Run in the background' }).click();
  await yes(page, /Turn (on|off) the permission/);
  await expect.poll(log.did).toEqual([forwarded, read, taken, read]);           // read again after the change
  await expect(page.getByRole('dialog')).toHaveCount(1);                        // the question is gone, the app's sheet is left
  await sheet.getByRole('button', { name: 'Close', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);                        // its way back is done before the next page

  await settings(page, 'windows');
  await row(page, 'Notes').click();
  // The first "Close" is the cross of the sheet, the last one closes the window.
  await page.getByRole('dialog', { name: 'Notes' }).getByRole('button', { name: 'Close', exact: true }).last().press('Enter');
  await expect.poll(log.did).toEqual([forwarded, read, taken, read, { act: 'windows.close', args: { id: 2 } }]);
  expect(log.ran()).toEqual([]);
});

test.describe('on two PCs', () => {
  test.use({ pcs: ['mercy', 'girni'] });

  test('girni greys what it lacks, mercy offers it', async ({ world }) => {
    const page = await into(world, 'mercy', 'phone');
    const lacks: [string, string][] = [['Wi-Fi', 'No Wi-Fi card'], ['Bluetooth', 'No adapter'], ['Cameras', 'No camera']];
    await go(page, 'mercy', 'settings');
    for (const [name] of lacks) await expect(row(page, name)).toBeVisible();
    await go(page);
    await page.getByRole('button', { name: 'Connect girni', exact: true }).click();
    await world.pairByCode(page, 'girni');
    await page.getByRole('button', { name: 'Unlock girni', exact: true }).click();
    await world.unlock(page);
    await go(page, 'girni', 'settings');
    const main = page.getByRole('main');
    for (const [name, why] of lacks) {
      await expect(main.getByText(why).first()).toBeVisible();
      await expect(main.getByRole('button', { name: new RegExp(`^${name}\\b`) })).toHaveCount(0);
    }
    await go(page, 'girni', 'settings', 'bluetooth');
    await expect(page.getByText('girni has no Bluetooth adapter.')).toBeVisible();
    await expect(page.getByRole('switch', { name: 'Bluetooth' })).toHaveCount(0);
  });
});
