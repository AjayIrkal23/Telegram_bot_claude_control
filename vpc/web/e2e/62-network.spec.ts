// Scenario 12 of tests.md 2, "Network": what the pages draw from the fixtures, and what a change makes vpc-root run.
import type { Page } from '@playwright/test';
import * as network from '../src/areas/network/scene-data.mjs';
import { yes } from './pc/ask.ts';
import { nowhere, since } from './pc/logs.ts';
import { expect, go, into, test, type World } from './work/pc.ts';

const HOME = 'd06b0a48-345b-489e-b09e-4d95e6cba49a';                    // a real form of uuid: vpc-root takes no other
const atHome = <T>(data: T): T => JSON.parse(JSON.stringify(data).replaceAll('u-home', HOME)) as T;
const PORTS = `wlp13s0:wifi:connected:${HOME}\nenp12s0:ethernet:connected:538116d1-bd7d-39ec-bd21-28583b122638\n`;
const DNS_VALUES = ['ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns,ipv4.ignore-auto-dns,ipv4.dad-timeout,ipv6.method,'
  + 'ipv6.addresses,ipv6.gateway,ipv6.dns,ipv6.ignore-auto-dns,ipv6.dns-search'];
const NEIGHBOUR = { ssid: 'Neighbour', ssid_b64: Buffer.from('Neighbour').toString('base64url'), signal: 70, security: 'WPA2', freq: 2412,
  saved_uuid: null, active: false };

/** What NetworkManager and the kernel would say on a PC with a Wi-Fi card and a cable, the cable leading out. */
const answers = (more: object[] = []) => [
  ...more,
  { argv: ['nmcli', '-t', '-f', 'RUNNING', 'general'], out: 'running\n' },
  { argv: ['nmcli', '-t', '-f', 'UUID,TYPE,ACTIVE,DEVICE,AUTOCONNECT,NAME', 'connection', 'show'], out: `${HOME}:802-11-wireless:yes:wlp13s0:yes:Home\n` },
  { argv: ['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE,CON-UUID', 'device', 'status'], out: PORTS },
  { argv: ['nmcli', '-t', '-f', 'WIFI', 'radio'], out: 'enabled\n' },
  { argv: ['nmcli', '-t', '-f', ...DNS_VALUES, 'connection', 'show'], out: 'ipv4.method:auto\nipv6.method:auto\n' },
  { argv: ['ip', '-j', 'route'], out: JSON.stringify([{ dst: 'default', gateway: '192.168.29.1', dev: 'enp12s0' }]) },
  { argv: ['ip', '-j', '-6'], out: '[]' },
];

function home(world: World, radio = true) {
  world.fixture('mercy', 'topics/net.json', atHome({ ...network.cabledNet, wifi: { ...network.cabledNet.wifi!, enabled: radio } }));
  world.fixture('mercy', 'topics/net_saved.json', atHome(network.saved));
}
const keep = (page: Page) => page.getByRole('button', { name: 'Keep on mercy', exact: true }).click();
/** Everything but the questions to NetworkManager (`nmcli -t`) and the kernel (`ip -j`): what would change the PC. */
const changes = (ran: string[][]) => ran.filter((argv) => !(argv[0] === 'nmcli' && argv.includes('-t')) && !(argv[0] === 'ip' && argv[1] === '-j'));

// What vpc-root does around a change that can go back: NetworkManager's checkpoint, the timer that undoes, their end.
const NM = ['org.freedesktop.NetworkManager', '/org/freedesktop/NetworkManager', 'org.freedesktop.NetworkManager'];
const id = expect.stringMatching(/^[0-9a-f]{12}$/);
const held = (flags: '0' | '2') => [                               // 2: a new connection goes with the way back
  ['busctl', '--json=short', 'call', ...NM, 'GetDeviceByIpIface', 's', 'wlp13s0'],
  ['busctl', '--json=short', 'call', ...NM, 'CheckpointCreate', 'aouu', '1', '/recorded', '90', flags],
];
const timer = ['systemd-run', expect.stringMatching(/^--unit=vpc-undo-[0-9a-f]{12}$/), '--on-active=60', '--timer-property=AccuracySec=1s',
  '/usr/bin/python3', '-I', '/opt/vpc/vpc/root/undo.py', id];
const done = [
  ['busctl', 'call', ...NM, 'CheckpointDestroy', 'o', '/recorded'],
  ['systemctl', 'stop', expect.stringMatching(/^vpc-undo-[0-9a-f]{12}\.timer$/)],
];

test('the pages draw the fixtures', async ({ world }) => {
  const page = await into(world);
  await go(page, 'mercy', 'settings', 'wifi');
  await expect(page.getByRole('button', { name: /^Guest Password needed/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Open / })).toBeVisible();
  await expect(page.getByText('Office 802.1X')).toBeVisible();
  await go(page, 'mercy', 'settings', 'addresses');
  await expect(page.getByText('192.168.29.12/24').first()).toBeVisible();
  await go(page, 'mercy', 'settings', 'usage');
  await expect(page.getByText('DOCKET-dataupload-sendviolationdata')).toBeVisible();
  await expect(page.getByText('cvat_server_with_a_very_long_container_name_1').first()).toBeVisible();
});

test('a DNS change and joining a Wi-Fi reach exec.log, the password of the Wi-Fi does not', async ({ world }) => {
  const SECRET = 'wifi-pass-91827';
  home(world);
  world.fixture('mercy', 'topics/wifi.json', { rows: [network.wifi.rows[0], NEIGHBOUR] });
  world.fixture('mercy', 'exec.json', answers([{
    argv: ['nmcli', '-t', '-f', 'SSID-HEX,SECURITY', 'device', 'wifi', 'list'], out: `${Buffer.from('Neighbour').toString('hex')}:WPA2\n`,
  }]));
  const page = await into(world);

  const dns = since(world);
  await go(page, 'mercy', 'settings', 'addresses');
  await page.getByRole('button', { name: /^Change the DNS servers of / }).click();
  const sheet = page.getByRole('dialog', { name: 'DNS' });
  await sheet.getByRole('tab', { name: 'Own servers' }).click();
  await sheet.getByRole('textbox', { name: 'Up to three servers' }).fill('9.9.9.9');
  await sheet.getByRole('button', { name: 'Change', exact: true }).click();
  const tried = ['nmcli', 'connection', 'modify', '--temporary', 'uuid', HOME, 'ipv4.dns', '9.9.9.9', 'ipv4.ignore-auto-dns', 'yes',
    'ipv6.dns', '', 'ipv6.ignore-auto-dns', 'yes'];
  const applied = [...held('0'), timer, tried, ['nmcli', 'device', 'reapply', 'wlp13s0']];
  await expect.poll(() => changes(dns.ran())).toEqual(applied);
  await keep(page);
  await expect.poll(() => changes(dns.ran())).toEqual([...applied, tried.filter((word) => word !== '--temporary'), ...done]);

  const join = since(world);
  await go(page, 'mercy', 'settings', 'wifi');
  await page.getByRole('button', { name: /^Neighbour/ }).click();
  const password = page.getByRole('dialog', { name: 'Neighbour' });
  await password.getByLabel('Password', { exact: true }).fill(SECRET);
  await password.getByRole('button', { name: 'Join', exact: true }).click();
  expect(changes(join.ran())).toEqual([]);                                      // asked first
  await yes(page, /Join Neighbour on mercy/);
  const loaded = () => join.ran().find((argv) => argv[0] === 'nmcli' && argv[2] === 'load')?.[3];
  await expect.poll(loaded).toMatch(/^\/run\/NetworkManager\/system-connections\/vpc-[0-9a-f-]{36}\.nmconnection$/);
  const uuid = loaded()!.slice(-49, -13);
  const joined = [...held('2'), timer, ['mkdir', '-p', '-m', '0755', '--', '/run/NetworkManager/system-connections'],
    ['restore'],                                                               // the keyfile with the password: not logged
    ['nmcli', 'connection', 'load', loaded()!], ['nmcli', '-w', '30', 'connection', 'up', 'uuid', uuid, 'ifname', 'wlp13s0']];
  await expect.poll(() => changes(join.ran())).toEqual(joined);
  await keep(page);
  await expect.poll(() => changes(join.ran())).toEqual([...joined, ['nmcli', 'connection', 'modify', 'uuid', uuid, 'connection.autoconnect', 'yes'], ...done]);
  nowhere(world, SECRET);
  expect(join.did()).toEqual([]);
});

test('Wi-Fi on asks nothing, off asks', async ({ world }) => {
  home(world, false);
  world.fixture('mercy', 'exec.json', answers());
  const page = await into(world);
  await go(page, 'mercy', 'settings', 'wifi');
  const radio = page.getByRole('switch', { name: 'Wi-Fi', exact: true });
  await expect(radio).not.toBeChecked();
  const log = since(world);
  await radio.click();
  await expect.poll(() => changes(log.ran())).toEqual([['nmcli', 'radio', 'wifi', 'on']]);
  await expect(page.getByRole('dialog')).toHaveCount(0);
  home(world);
  await expect(radio).toBeChecked();
  await radio.click();
  await expect(page.getByRole('dialog').filter({ hasText: /Turn off Wi-Fi on mercy/ })).toBeVisible();
  expect(changes(log.ran())).toHaveLength(1);
  await yes(page, /Turn off Wi-Fi on mercy/);
  await expect.poll(() => changes(log.ran())).toEqual([['nmcli', 'radio', 'wifi', 'on'], timer, ['nmcli', 'radio', 'wifi', 'off']]);
});

test.describe('on two PCs', () => {
  test.use({ pcs: ['mercy', 'girni'] });

  test('a speed test shows its result, and Run is grey on the other PC meanwhile', async ({ world }) => {
    world.fixture('mercy', 'acts/speed.run.json', {});
    const page = await into(world);
    await page.getByRole('button', { name: 'Connect girni', exact: true }).click();
    await world.pairByCode(page, 'girni');
    await page.getByRole('button', { name: 'Unlock girni', exact: true }).click();
    await world.unlock(page);
    const run = page.getByRole('button', { name: 'Run', exact: true });
    const log = since(world);
    await go(page, 'mercy', 'settings', 'speed');
    await run.click();
    await expect.poll(log.did).toEqual([{ act: 'speed.run', args: {} }]);
    world.fixture('mercy', 'topics/speed.json', { phase: 'down', mbps: 240, bytes: 5e8 });
    await expect(page.getByText('240 Mbit/s')).toBeVisible();
    await expect(run).toBeDisabled();

    await go(page, 'girni', 'settings', 'speed');
    await expect(page.getByText('mercy is testing the same line.')).toBeVisible();
    await expect(run).toBeDisabled();

    world.fixture('mercy', 'topics/speed.json', { phase: 'done', mbps: 0, bytes: 2e9, result: network.result });
    await expect(run).toBeEnabled();                                             // girni may again
    await go(page, 'mercy', 'settings', 'speed');
    await expect(page.getByText('943.4 Mbit/s', { exact: true })).toBeVisible();
    await expect(page.getByText('65.9 Mbit/s', { exact: true })).toBeVisible();
    expect(log.ran()).toEqual([]);
  });
});
