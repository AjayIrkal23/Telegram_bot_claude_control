// Scenario 13 of tests.md 2, "Devices": what Bluetooth, sound, printers and drives send, and a pairing question.
import type { Page, WebSocketRoute } from '@playwright/test';
import * as devices from '../src/areas/devices/scene-data.mjs';
import { nowhere, since } from './pc/logs.ts';
import { yes } from './pc/ask.ts';
import { expect, go, into, reload, test } from './work/pc.ts';

const [HEADSET, KEYS, FOUND] = devices.bt.devices;
const SPEAKER = devices.sound.sinks[0]!.ref;
const address = (one: { address: string }) => ({ address: one.address });

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });

test('Bluetooth sends exactly these lines to acts.log', async ({ world }) => {
  const page = await into(world);
  const log = since(world);
  await go(page, 'mercy', 'settings', 'bluetooth');
  await page.getByRole('switch', { name: 'Visible to others' }).click();
  await button(page, `Pair ${FOUND!.name}`).click();
  await button(page, 'Stop').click();
  await page.getByRole('button', { name: new RegExp(`^${HEADSET!.name} `) }).click();
  const sheet = page.getByRole('dialog', { name: HEADSET!.name });
  await sheet.getByRole('switch', { name: 'Trusted' }).click();
  await sheet.getByRole('button', { name: 'Disconnect', exact: true }).click();
  await sheet.getByRole('button', { name: 'Close', exact: true }).click();
  await page.getByRole('button', { name: new RegExp(`^${KEYS!.name} `) }).click();
  await page.getByRole('dialog', { name: KEYS!.name }).getByRole('button', { name: 'Forget', exact: true }).click();
  await yes(page, /Forget MX Keys on mercy/);
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('switch', { name: 'Bluetooth' }).click();
  await expect(page.getByRole('dialog').filter({ hasText: 'MX Keys stops working.' })).toBeVisible();
  await yes(page, /Turn off Bluetooth on mercy/);
  await expect.poll(log.did).toEqual([
    { act: 'bt.discoverable', args: { on: true } },
    { act: 'bt.pair', args: address(FOUND!) },
    { act: 'bt.scan', args: { on: false } },
    { act: 'bt.trust', args: { ...address(HEADSET!), on: false } },
    { act: 'bt.disconnect', args: address(HEADSET!) },
    { act: 'bt.forget', args: address(KEYS!) },
    { act: 'bt.power', args: { on: false } },
  ]);
  expect(log.ran()).toEqual([]);
});

test('sound and printers send exactly these lines to acts.log', async ({ world }) => {
  const page = await into(world);
  const log = since(world);
  const name = devices.sound.sinks[0]!.name;
  await go(page, 'mercy', 'settings', 'sound');
  const output = page.getByRole('region', { name: `Output: ${name}` });
  await output.getByRole('button', { name: `Mute ${name}` }).click();
  await output.getByRole('button', { name: `Test left of ${name}` }).click();
  await button(page, `Use ${devices.sound.sinks[1]!.name}`).click();                  // a speaker asks nothing
  await output.getByRole('slider', { name: 'Volume' }).press('ArrowLeft');
  await expect.poll(() => log.did().length).toBeGreaterThanOrEqual(4);
  expect(log.did().slice(0, 3)).toEqual([
    { act: 'sound.mute', args: { kind: 'sink', ref: SPEAKER, on: true } },
    { act: 'sound.test', args: { ref: SPEAKER, side: 'left' } },
    { act: 'sound.default', args: { kind: 'sink', ref: 'hdmi' } },
  ]);
  // A live slider says a value once: not again when the key that moved it is let go.
  expect(log.did().slice(3)).toEqual([{ act: 'sound.volume', args: { kind: 'sink', ref: SPEAKER, value: expect.closeTo(0.99, 2) } }]);

  const printed = since(world);
  const [stopped, printing] = devices.printers.rows;
  await go(page, 'mercy', 'settings', 'printers');
  const first = page.getByRole('region', { name: stopped!.name });
  await first.getByRole('button', { name: 'Resume', exact: true }).click();
  await first.getByRole('button', { name: 'Test page', exact: true }).click();
  await yes(page, /Print a test page/);
  await first.getByRole('button', { name: 'Make default', exact: true }).click();
  await yes(page, /the default printer/);
  await button(page, `Cancel ${printing!.jobs[0]!.title}`).click();
  await yes(page, /Cancel this print job/);
  await expect.poll(printed.did).toEqual([
    { act: 'print.resume', args: { printer: stopped!.name } },
    { act: 'print.testpage', args: { printer: stopped!.name } },
    { act: 'print.default', args: { printer: stopped!.name } },
    { act: 'print.cancel', args: { job: printing!.jobs[0]!.id } },
  ]);
  expect(log.ran()).toEqual([]);
});

/** udisks' answer for one closed stick of this id, as `vpc/tests/data/root_verbs/drives.py` puts such an answer together. */
function closedStick(id: string) {
  const say = (type: string, data: unknown) => ({ type, data });
  const root = '/org/freedesktop/UDisks2';
  const face = 'org.freedesktop.UDisks2.';
  return say('a{oa{sa{sv}}}', [{
    [`${root}/drives/stick`]: { [`${face}Drive`]: { ConnectionBus: say('s', 'usb'), Removable: say('b', true), MediaRemovable: say('b', false) } },
    [`${root}/block_devices/sda2`]: {
      [`${face}Block`]: { Device: say('ay', [...Buffer.from('/dev/sda2'), 0]), Drive: say('o', `${root}/drives/stick`), HintSystem: say('b', false),
        HintIgnore: say('b', false), Id: say('s', id), IdUUID: say('s', 'bbbb-2') },
      [`${face}Encrypted`]: { CleartextDevice: say('o', '/') },
    },
  }]);
}

test('drives send exactly these lines, and the passphrase of one is in no log', async ({ world }) => {
  const SECRET = 'drive-phrase-4711';
  const [stick, locked] = devices.drives.rows;
  world.fixture('mercy', 'exec.json', [{ argv: ['busctl', '--json=short', 'call', 'org.freedesktop.UDisks2'], out: JSON.stringify(closedStick(locked!.id)) }]);
  const page = await into(world);
  const log = since(world);
  await go(page, 'mercy', 'settings', 'drives');
  const first = page.getByRole('region', { name: stick!.name });
  await first.getByRole('button', { name: 'Unmount', exact: true }).click();
  await first.getByRole('button', { name: 'Eject', exact: true }).click();
  await yes(page, /Eject A USB stick/);
  await expect.poll(log.did).toEqual([{ act: 'drive.unmount', args: { id: stick!.id } }, { act: 'drive.eject', args: { id: stick!.id } }]);

  await page.getByRole('region', { name: locked!.name }).getByRole('button', { name: 'Unlock', exact: true }).click();
  const sheet = page.getByRole('dialog', { name: `Unlock ${locked!.name}` });
  await sheet.getByLabel('Passphrase').fill(SECRET);
  await sheet.getByRole('button', { name: /^Unlock/ }).click();
  await expect.poll(log.ran).toHaveLength(2);
  const [asked, unlock] = log.ran();
  expect(asked!.slice(0, 4)).toEqual(['busctl', '--json=short', 'call', 'org.freedesktop.UDisks2']);
  expect(unlock!.slice(0, 2)).toEqual(['/usr/sbin/runuser', '-u']);
  expect(unlock!.at(-1)).toBe('/dev/sda2');
  nowhere(world, SECRET);
});

test('a pairing question appears on any page, and its answer arrives as bt.answer', async ({ world }) => {
  const page = await into(world);
  // No Bluetooth device is paired in a test: what the agent would send is put on the page's own socket.
  let line: WebSocketRoute | undefined;
  await page.routeWebSocket(/\/ws\/rpc/, (socket) => { socket.connectToServer(); line = socket; });
  await reload(page);
  const log = since(world);
  const ask = (more: object) => line!.send(JSON.stringify({ t: 'ask', ask: { device: FOUND!.address, name: 'Speaker of the hall', ...more } }));
  const sheet = page.getByRole('dialog', { name: 'Speaker of the hall' });

  await go(page, 'mercy', 'settings', 'appearance');
  ask({ id: 'q1', kind: 'confirm', value: '123456' });
  await expect(sheet).toContainText('123456');
  await sheet.getByRole('button', { name: 'Yes', exact: true }).click();
  await expect.poll(log.did).toEqual([{ act: 'bt.answer', args: { ask: 'q1', ok: true } }]);
  await expect(sheet).toHaveCount(0);

  await go(page, 'mercy', 'files');
  ask({ id: 'q2', kind: 'pin' });
  await sheet.getByRole('textbox', { name: 'PIN of the device' }).fill('0000');
  await sheet.getByRole('textbox', { name: 'PIN of the device' }).press('Enter');
  await expect.poll(log.did).toEqual([{ act: 'bt.answer', args: { ask: 'q1', ok: true } }, { act: 'bt.answer', args: { ask: 'q2', ok: true, value: '0000' } }]);

  ask({ id: 'q3', kind: 'show', value: '482901' });
  await expect(sheet).toContainText('482901');
  ask({ id: 'q3', kind: 'done' });
  await expect(sheet).toHaveCount(0);
  expect(log.did()).toHaveLength(2);                                            // the PC took it away itself
});
