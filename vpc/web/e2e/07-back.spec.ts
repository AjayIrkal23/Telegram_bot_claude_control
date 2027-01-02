// Scenario 7 (tests.md 2): a change with a way back of vpc-root. Keep is taken only from a connection that was made
// after the change, which proves that the PC can still be reached; without Keep it goes back after 60 s.
import type { Page } from '@playwright/test';
import * as network from '../src/areas/network/scene-data.mjs';
import { since } from './pc/logs.ts';
import { expect, go, into, test, type World } from './work/pc.ts';

const HOME = 'd06b0a48-345b-489e-b09e-4d95e6cba49a';
const DNS = ['ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns,ipv4.ignore-auto-dns,ipv4.dad-timeout,ipv6.method,'
  + 'ipv6.addresses,ipv6.gateway,ipv6.dns,ipv6.ignore-auto-dns,ipv6.dns-search'];
const atHome = <T>(data: T): T => JSON.parse(JSON.stringify(data).replaceAll('u-home', HOME)) as T;

/** A PC on a cable with a Wi-Fi card, as NetworkManager and the kernel would say it. */
function home(world: World) {
  world.fixture('mercy', 'topics/net.json', atHome(network.cabledNet));
  world.fixture('mercy', 'topics/net_saved.json', atHome(network.saved));
  world.fixture('mercy', 'exec.json', [
    { argv: ['nmcli', '-t', '-f', 'RUNNING', 'general'], out: 'running\n' },
    { argv: ['nmcli', '-t', '-f', 'UUID,TYPE,ACTIVE,DEVICE,AUTOCONNECT,NAME', 'connection', 'show'], out: `${HOME}:802-11-wireless:yes:wlp13s0:yes:Home\n` },
    { argv: ['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE,CON-UUID', 'device', 'status'], out: `wlp13s0:wifi:connected:${HOME}\n` },
    { argv: ['nmcli', '-t', '-f', 'WIFI', 'radio'], out: 'enabled\n' },
    { argv: ['nmcli', '-t', '-f', ...DNS, 'connection', 'show'], out: 'ipv4.method:auto\nipv6.method:auto\n' },
    { argv: ['ip', '-j', 'route'], out: JSON.stringify([{ dst: 'default', gateway: '192.168.29.1', dev: 'wlp13s0' }]) },
    { argv: ['ip', '-j', '-6'], out: '[]' },
  ]);
}

async function changeDns(page: Page, server: string) {
  await go(page, 'mercy', 'settings', 'addresses');
  await page.getByRole('button', { name: /^Change the DNS servers of / }).click();
  const sheet = page.getByRole('dialog', { name: 'DNS' });
  await sheet.getByRole('tab', { name: 'Own servers' }).click();
  await sheet.getByRole('textbox', { name: 'Up to three servers' }).fill(server);
  await sheet.getByRole('button', { name: 'Change', exact: true }).click();
}

const permanent = (ran: string[][]) => ran.filter((argv) => argv[0] === 'nmcli' && argv[2] === 'modify' && !argv.includes('--temporary'));
const sockets = (page: Page) => {
  const seen: string[] = [];
  page.on('websocket', (socket) => { if (socket.url().endsWith('/ws/rpc')) seen.push(socket.url()); });
  return seen;
};

test('a DNS change is kept from a new connection, and one without Keep goes back after a minute', async ({ world }) => {
  home(world);
  const page = await world.open('mercy', { size: 'desk' });
  const opened = sockets(page);
  await world.pairByCode(page, 'mercy');
  await page.getByRole('button', { name: 'Unlock mercy', exact: true }).first().click();
  await world.unlock(page);
  const log = since(world);
  const keep = page.getByRole('button', { name: 'Keep on mercy', exact: true });

  const before = opened.length;
  await changeDns(page, '9.9.9.9');
  await expect(keep).toBeVisible();
  expect(opened.length).toBeGreaterThan(before);                       // Keep is offered over a connection made after it
  await keep.click();
  await expect(keep).toHaveCount(0);
  await expect.poll(() => permanent(log.ran()).length).toBe(1);
  expect(log.ran().some((argv) => argv.includes('CheckpointDestroy'))).toBe(true);
  expect(log.ran().some((argv) => argv.includes('CheckpointRollback'))).toBe(false);

  const second = since(world);
  await changeDns(page, '1.1.1.1');
  await expect(keep).toBeVisible();
  world.clock(61);
  await expect.poll(() => second.ran().some((argv) => argv.includes('CheckpointRollback') || argv[0] === 'restore')).toBe(true);
  await expect(keep).toHaveCount(0);
  expect(permanent(second.ran())).toEqual([]);
});
