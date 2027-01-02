// Scenario 8 (tests.md 2): a signed action that is sent again or altered, or that comes with a wrong PIN, is refused; five
// wrong PINs lock the device out and are told in the chat, once; nothing else of a working day is told there, and
// Activity shows what was done and what was refused.
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import type { Page, WebSocketRoute } from '@playwright/test';
import { typePin } from './app/steps.ts';
import { yes } from './pc/ask.ts';
import { since } from './pc/logs.ts';
import { drawn } from './pc/screen.ts';
import { confirm, expect, folderOf, go, test, type World } from './work/pc.ts';

type Sent = { t: string; id: number; rid?: string; body?: string; sig?: string; ok?: boolean; code?: string };

/** The page's own line to the PC, held by the test: what it sends is kept, and the test can send on it too. */
async function tapped(world: World) {
  const page = await world.open('mercy', { size: 'desk' });
  const line = { sent: [] as Sent[], got: [] as Sent[], up: undefined as WebSocketRoute | undefined };
  await page.routeWebSocket(/\/ws\/rpc$/, (ws) => {
    const up = ws.connectToServer();
    line.up = up;
    ws.onMessage((message) => { line.sent.push(JSON.parse(String(message))); up.send(message); });
    up.onMessage((message) => { line.got.push(JSON.parse(String(message))); ws.send(message); });
  });
  await page.reload();
  await world.pairByCode(page, 'mercy');
  await page.getByRole('button', { name: 'Unlock mercy', exact: true }).first().click();
  await world.unlock(page);
  /** Sends a message of the test's own and returns the PC's answer to it. */
  const answer = async (message: Sent) => {
    line.up!.send(JSON.stringify(message));
    await expect.poll(() => line.got.some(({ id }) => id === message.id)).toBe(true);
    return line.got.find(({ id }) => id === message.id)!;
  };
  return { page, line, answer };
}

const restarts = (ran: string[][]) => ran.filter((argv) => argv[1] === 'restart');
/** Up to the pad that asks for the PIN: the step is held, or with a keyboard the PC's name is typed. */
const unlockDesktop = async (page: Page) => {
  await go(page, 'mercy', 'settings', 'power');
  await page.getByRole('button', { name: 'Unlock desktop', exact: true }).click();
  const word = page.getByRole('dialog').filter({ hasText: 'or type mercy and press Enter' }).getByRole('textbox');
  await word.fill('mercy');
  await word.press('Enter');
  await expect(page.getByRole('dialog').getByRole('button', { name: '1', exact: true })).toBeVisible();
};

test('a signed action is taken once, five wrong PINs lock out and are told once, and Activity shows the day', async ({ world, home }) => {
  // A start tells nothing: the one message is that the stack set the PIN.
  expect(world.sent().map(({ text }) => text)).toEqual(['<b>mercy</b>\nThe PIN of mercy was set.']);
  mkdirSync(join(folderOf(world), 'work'), { recursive: true });
  writeFileSync(join(folderOf(world), 'work', 'old notes.txt'), 'gone soon');
  world.fixture('mercy', 'acts/power.unlock.json', { changed: true });
  const { page, line, answer } = await tapped(world);
  await expect.poll(() => world.sent().some(({ text }) => text?.includes('New device'))).toBe(true);
  const told = world.sent().length;
  const log = since(world);
  expect(home).not.toBe('');

  // An opened screen.
  await go(page, 'mercy', 'screen');
  await drawn(page);

  // A restarted unit: it is protected, so the step is signed and asks for the PIN.
  world.fixture('mercy', 'exec.json', [{ argv: ['systemctl', 'show'], out: 'Id=gdm.service\nNames=gdm.service\nLoadState=loaded\n' }]);
  await go(page, 'mercy', 'settings', 'services');
  await page.getByRole('searchbox', { name: 'Search' }).fill('gdm');
  await page.getByRole('list', { name: 'Services' }).getByRole('button', { name: /^gdm(\.service)? / }).first().click();
  await page.getByRole('dialog').first().getByRole('button', { name: 'Restart', exact: true }).click();
  await confirm(world, page, () => restarts(log.ran()).length === 1);
  await expect(page.getByRole('dialog')).toHaveCount(1);
  await page.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).click();

  // A deleted file.
  await go(page, 'mercy', 'files', 'at', join(folderOf(world), 'work'));
  await page.getByRole('checkbox', { name: 'Select old notes.txt' }).first().click();
  await page.getByRole('button', { name: 'Trash', exact: true }).click();
  await yes(page, /Move old notes\.txt to the trash of mercy/);
  await expect(page.getByRole('button', { name: 'old notes.txt', exact: true })).toHaveCount(0);

  // A changed setting.
  await go(page, 'mercy', 'settings', 'accessibility');
  const motion = page.getByRole('switch', { name: 'Animations', exact: true });
  const was = await motion.isChecked();
  await motion.click();
  await expect(motion).toBeChecked({ checked: !was });

  // The unlocked desktop.
  await unlockDesktop(page);
  const proof = page.getByRole('dialog').filter({ has: page.getByRole('button', { name: '1', exact: true }) });
  await typePin(page, world.about.pin);
  await expect(proof).toHaveCount(0);
  await expect.poll(() => world.acts('mercy').some(({ act }) => act === 'power.unlock')).toBe(true);

  // The restart once more, word for word, and then with another unit in it: neither runs anything.
  const restart = line.sent.findLast((message) => message.t === 'root' && message.body?.includes('gdm.service'))!;
  const again = await answer({ ...restart, id: 9001, rid: 'replayed0001' });
  expect(again).toMatchObject({ ok: false });
  const altered = await answer({ ...restart, id: 9002, rid: 'altered00001', body: restart.body!.replace('gdm.service', 'ssh.service') });
  expect(altered).toMatchObject({ ok: false });
  expect(restarts(log.ran())).toEqual([['systemctl', 'restart', '--', 'gdm.service']]);
  expect(world.sent()).toHaveLength(told);                                    // nothing of all this was told in the chat

  // Five wrong PINs.
  const unlocked = world.acts('mercy').filter(({ act }) => act === 'power.unlock').length;
  await unlockDesktop(page);
  for (const left of [4, 3, 2, 1]) {
    await typePin(page, '111113');
    await expect(proof.getByRole('alert').filter({ hasText: `Wrong PIN. ${left} ${left === 1 ? 'try' : 'tries'} left.` })).toBeVisible();
  }
  expect(world.sent()).toHaveLength(told);                                    // four are silent
  await typePin(page, '111113');
  await expect(proof.getByRole('alert').filter({ hasText: 'Too many wrong PINs.' })).toBeVisible();
  await expect.poll(() => world.sent().length).toBe(told + 1);
  for (const digit of world.about.pin) await expect(proof.getByRole('button', { name: digit, exact: true })).toBeDisabled();
  expect(world.acts('mercy').filter(({ act }) => act === 'power.unlock')).toHaveLength(unlocked);
  await proof.getByRole('button', { name: 'Close', exact: true }).click();
  await page.waitForTimeout(500);
  expect(world.sent()).toHaveLength(told + 1);

  // Activity.
  await go(page, 'mercy', 'settings', 'activity');
  const main = page.getByRole('main');
  for (const line of [
    /gdm\.service, restart · refused ·/,                                     // the one that was sent again
    /gdm\.service, restart · Chrome/,                                        // the restarted unit
    /\/work\/old notes\.txt ·/,                                              // the deleted file
    /a\.motion, /,                                                           // the changed setting
    /PIN, 5 times ·/,
  ]) await expect(main.getByText(line).first()).toBeVisible();
  await expect(main.getByText('Unlock the desktop', { exact: true }).first()).toBeVisible();
});
