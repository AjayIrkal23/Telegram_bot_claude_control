// Scenario 25 (tests.md 2): the web login. A new browser is shown the form and nothing about him; wrong words get one
// answer in the same time; the right ones show both PCs, but control only after his yes on the phone; "only for today"
// leaves nothing behind; "Not me" in the chat throws out at once; a girni that was off hears of a new password late.
import type { Page, WebSocket } from '@playwright/test';
import { allowByNumber, proven } from './app/steps.ts';
import { form, kept, PASSWORD, phoneWithBoth, setLogin, signIn, trustGirni } from './login/steps.ts';
import { go, terminals } from './work/pc.ts';
import { expect, test, type World } from './world.ts';

const WRONG = 'another long sentence 4711';
/** Anything of him: the names of his PCs and his own, what he signs in with, and any figure. */
const HIS = /mercy|girni|ajay|tester|blue\.heron|\d ?(%|[KMGT]B\b)/i;
const words = (page: Page) => page.evaluate(() => `${document.title}\n${document.body.innerText}`);
const median = (times: number[]) => [...times].sort((a, b) => a - b)[Math.floor(times.length / 2)];
const sockets = (page: Page, host: string) => {
  const all: { socket: WebSocket; got: string[] }[] = [];
  page.on('websocket', (socket) => {
    if (new URL(socket.url()).host !== host) return;
    const one = { socket, got: [] as string[] };
    all.push(one);
    socket.on('framereceived', ({ payload }) => one.got.push(String(payload)));
  });
  return all;
};
const figures = (page: Page) => page.getByText(/^\d+ %$/);
const notMe = (world: World) => world.sent().flatMap((message) => (message.reply_markup as { inline_keyboard?: { callback_data?: string }[][] } | undefined)?.inline_keyboard ?? [])
  .flat().map(({ callback_data }) => callback_data ?? '').filter((data) => data.startsWith('vpc:notme:'))
  .map((data) => { const [, , , device, round] = data.split(':'); return { ...(device ? { device } : {}), round: Number(round) }; });

test('"This app" offers to show girni with the login too', async ({ world }) => {
  const phone = await phoneWithBoth(world);
  await setLogin(world, phone);
  await expect(phone.getByText('Show girni too?')).toBeVisible();
  await phone.getByRole('button', { name: 'Yes', exact: true }).click();
  await proven(world, phone, () => phone.getByText(/shows mercy, girni/).isVisible());
});

test('a login set in Telegram: the page says nothing of him, wrong words get one answer in one time, the right ones show both PCs', async ({ world }) => {
  const phone = await phoneWithBoth(world);
  await setLogin(world, phone);
  await trustGirni(world);

  const desk = await world.open('mercy', { size: 'desk' });
  await expect(form(desk)).toBeVisible();
  expect(await words(desk)).not.toMatch(HIS);
  await desk.getByRole('button', { name: 'Another way in', exact: true }).click();
  await expect(desk.getByRole('button', { name: 'No code at hand? Connect by number', exact: true })).toBeVisible();
  expect(await words(desk)).not.toMatch(HIS);
  await desk.getByRole('button', { name: 'Back', exact: true }).click();

  // Twenty tries, a wrong name and a wrong password in turn, each timed on the socket from the try to the answer.
  const times: Record<string, number[]> = { name: [], password: [] };
  let kind = 'name';
  let sent = 0;
  desk.on('websocket', (socket) => {
    socket.on('framesent', ({ payload }) => { if (String(payload).startsWith('{"t":"login"')) sent = performance.now(); });
    socket.on('framereceived', ({ payload }) => {
      if (sent && String(payload).includes('"refused"')) { times[kind].push(performance.now() - sent); sent = 0; }
    });
  });
  for (let turn = 0; turn < 20; turn++) {
    if (turn === 10) world.clock(601);                       // ten in ten minutes are as many as this address may try
    kind = turn % 2 ? 'password' : 'name';
    await signIn(desk, kind === 'name' ? { user: 'somebody.else' } : { password: WRONG });
    await expect.poll(() => times[kind].length).toBe(Math.floor(turn / 2) + 1);
    await expect(desk.getByRole('alert')).toHaveText('Name or password is wrong.');
    await expect(desk.getByLabel('Password')).toHaveValue('');
  }
  const [name, password] = [median(times.name), median(times.password)];
  expect(Math.max(name, password), JSON.stringify(times)).toBeLessThanOrEqual(Math.min(name, password) * 1.1);
  expect(await words(desk)).not.toMatch(/mercy|girni/i);

  world.clock(601);
  await signIn(desk);
  await expect(form(desk)).toHaveCount(0);
  await expect(desk.getByRole('button', { name: 'More for mercy', exact: true }).or(desk.getByRole('heading', { name: /mercy/ })).first()).toBeVisible();
  await expect(desk.getByText('girni', { exact: false }).first()).toBeVisible();
  await expect.poll(() => figures(desk).count()).toBeGreaterThanOrEqual(4);     // processor and memory of both
  await expect(desk.getByRole('dialog')).toHaveCount(0);
});

test('a browser that signed in controls after his yes, stays signed in, does a lost action once and signs out everywhere', async ({ world }) => {
  const phone = await phoneWithBoth(world);
  await setLogin(world, phone);
  const desk = await world.open('mercy', { size: 'desk' });
  await world.passkey(desk);
  // The connection to mercy loses the answer of the next action once, together with the socket.
  let lose = 0;
  const lost: string[] = [];
  await desk.routeWebSocket(`wss://${world.about.pcs.mercy.host}/ws/rpc`, (page) => {
    const pc = page.connectToServer();
    let waited = 0;
    page.onMessage((message) => {
      const { t, id, act } = JSON.parse(String(message)) as { t: string; id?: number; act?: string };
      if (lose && t === 'req' && act === 'power.lock') { waited = id!; lose = 0; }
      if (t === 'answer') lost.push('asked');
      pc.send(message);
    });
    pc.onMessage((message) => {
      const { t, id } = JSON.parse(String(message)) as { t: string; id?: number };
      if (waited && t === 'res' && id === waited) { waited = 0; lost.push('lost'); void page.close(); void pc.close(); return; }
      page.send(message);
    });
  });
  await desk.reload();
  await signIn(desk);
  await expect(form(desk)).toHaveCount(0);

  // The terminal asks for his yes on the phone; then the PIN opens it, and a passkey is made for the next time.
  await desk.getByRole('button', { name: 'Terminal', exact: true }).first().click();
  const sheet = desk.getByRole('dialog', { name: 'Confirm this browser' });
  await expect(sheet).toBeVisible();
  expect([world.acts('mercy'), terminals(world)]).toEqual([[], []]);     // a browser that only looks did nothing
  await sheet.getByRole('button', { name: 'Connect this browser', exact: true }).click();
  const shown = sheet.getByLabel(/^Number \d{4} \d{4}$/);
  await expect(shown).toBeVisible();
  await allowByNumber(world, phone, 'mercy', (await shown.textContent())!.replace(/\D/g, ''));
  await expect(sheet).toHaveCount(0);
  // Let in and open for this once; it gets a name. The offer of a passkey is closed: the PIN is tried first.
  await desk.getByRole('dialog', { name: 'Name this browser' }).getByRole('button', { name: 'Go on', exact: true }).click();
  await expect(desk.getByRole('button', { name: 'Make a passkey', exact: true })).toBeVisible();
  await desk.keyboard.press('Escape');

  // Signed in also after a reload; what the lock shut, the PIN opens, and after it the passkey that it offers.
  await desk.reload();
  await expect(form(desk)).toHaveCount(0);
  const unlock = desk.getByRole('dialog', { name: 'Unlock mercy' });
  const lockedAgain = async () => {
    await go(desk);
    await desk.getByRole('button', { name: 'More for mercy', exact: true }).click();
    await desk.getByRole('dialog').getByRole('button', { name: 'Lock mercy', exact: true }).click();
    await go(desk, 'mercy', 'overview');                       // a locked page of a computer asks by itself
  };
  const open = async () => {
    await expect(unlock).toHaveCount(0);
    await expect(desk.getByRole('button', { name: 'Unlock mercy', exact: true })).toHaveCount(0);
  };
  await lockedAgain();
  await world.unlock(desk, world.about.pin, true);
  await desk.getByRole('button', { name: 'Make a passkey', exact: true }).click();
  await expect(desk.getByText('Next time your passkey unlocks mercy.')).toBeVisible();
  await open();
  // A browser with a passkey is asked for it, not for the PIN alone (contracts 6.2).
  await lockedAgain();
  // By the keyboard: a press so soon after another one at the same place counts as a double tap and is dropped.
  await unlock.getByRole('button', { name: 'Use passkey', exact: true }).press('Enter');
  await open();

  // An answer that got lost is asked for on the new socket; the PC did it once.
  await go(desk, 'mercy', 'overview');
  lose = 1;
  await desk.getByRole('button', { name: 'Lock', exact: true }).first().click();
  await expect.poll(() => lost).toEqual(['lost', 'asked']);
  expect(world.acts('mercy').filter(({ act }) => act === 'power.lock')).toHaveLength(1);
  // Signing out from Home, with the tick for all his PCs: the form again, and neither PC keeps this browser.
  await go(desk);
  await desk.getByRole('button', { name: 'Sign out', exact: true }).click();
  const leave = desk.getByRole('dialog', { name: 'Sign out of mercy on this device?' });
  await expect(leave.getByRole('checkbox', { name: 'On all my PCs' })).toBeChecked();
  await leave.getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(form(desk)).toBeVisible();
  for (const pc of ['mercy', 'girni']) {
    const rows = async () => (await world.admin<{ rows: { login?: unknown }[] }>(pc, 'devices')).rows.filter((row) => row.login);
    await expect.poll(rows).toHaveLength(0);
  }
});

test('"only for today" leaves nothing behind, and "Not me" throws out at once and holds the password', async ({ world }) => {
  const phone = await phoneWithBoth(world);
  await setLogin(world, phone);
  const desk = await world.open('mercy', { size: 'desk' });
  // Everything the browser keeps for this address, down to each entry of its databases.
  const left = () => desk.evaluate(async () => {
    const got = <T,>(ask: IDBRequest<T>) => new Promise<T>((done, failed) => { ask.onsuccess = () => done(ask.result); ask.onerror = () => failed(ask.error); });
    const entries: unknown[] = [];
    for (const { name } of await indexedDB.databases()) {
      const base = await got(indexedDB.open(name!));
      for (const store of base.objectStoreNames) {
        const all = base.transaction(store).objectStore(store);
        const [keys, values] = await Promise.all([got(all.getAllKeys()), got(all.getAll())]);
        keys.forEach((key, at) => entries.push([name, store, key, values[at]]));
      }
      base.close();
    }
    return JSON.stringify({
      entries, local: { ...localStorage }, session: { ...sessionStorage }, cookies: document.cookie,
      caches: await caches.keys(), workers: (await navigator.serviceWorker.getRegistrations()).length,
    });
  });
  const nothing = JSON.stringify({ entries: [], local: {}, session: {}, cookies: '', caches: [], workers: 0 });
  await signIn(desk, { stay: false });
  await expect(form(desk)).toHaveCount(0);
  await expect.poll(() => figures(desk).count()).toBeGreaterThanOrEqual(2);
  expect(await left()).toBe(nothing);
  await desk.reload();
  await expect(form(desk)).toBeVisible();
  expect(await left()).toBe(nothing);

  // "Not me" from the chat: out within two seconds, and the right password opens nothing.
  await signIn(desk);
  await expect(form(desk)).toHaveCount(0);
  await expect.poll(() => notMe(world).length).toBeGreaterThanOrEqual(2);
  const newest = notMe(world).at(-1)!;
  expect(await world.chat('mercy', 'not_me', newest)).toEqual({ done: 'now' });
  await expect(form(desk)).toBeVisible({ timeout: 2000 });
  await signIn(desk);
  await expect(desk.getByRole('alert')).toContainText(/lets nobody in|opens nothing/);
  await expect(form(desk)).toBeVisible();

  // Another message of the same round: done, not twice. A new password ends the hold, and an old message shuts nothing.
  expect(await world.chat('mercy', 'not_me', notMe(world)[0])).toEqual({ done: 'already' });
  await setLogin(world, phone, `${PASSWORD} again`);
  expect(await world.chat('mercy', 'not_me', newest)).toEqual({ done: 'old' });
  expect(kept(world).hold).toBeNull();
  await signIn(desk, { password: `${PASSWORD} again` });
  await expect(form(desk)).toHaveCount(0);
  await desk.close();
  const last = notMe(world).at(-1)!;
  expect(last.device).toBeTruthy();
  expect(await world.chat('mercy', 'not_me', last)).toEqual({ done: 'now' });
  await expect.poll(async () => (await world.admin<{ rows: { login?: unknown }[] }>('mercy', 'devices')).rows.filter((row) => row.login)).toHaveLength(0);
});

test('girni, off while the password changed, lets the old browser in no longer than the hour of its pass', async ({ world }) => {
  const phone = await phoneWithBoth(world);
  await setLogin(world, phone);
  await trustGirni(world);
  const desk = await world.open('mercy', { size: 'desk' });
  const girni = sockets(desk, world.about.pcs.girni.host);
  await signIn(desk);
  await expect(form(desk)).toHaveCount(0);
  await expect.poll(() => girni.some(({ got }) => got.some((frame) => frame.startsWith('{"t":"ready"')))).toBe(true);

  await world.off('girni');
  await setLogin(world, phone, `${PASSWORD} again`);
  await expect(form(desk)).toBeVisible();
  const before = girni.length;
  await world.on('girni');
  // It does not know yet: the pass that the browser holds still runs.
  await expect.poll(() => girni.slice(before).some(({ got }) => got.some((frame) => frame.startsWith('{"t":"ready"'))), { timeout: 30_000 }).toBe(true);
  const open = girni.at(-1)!;
  const let_in = () => girni.flatMap(({ got }) => got).filter((frame) => frame.startsWith('{"t":"ready"')).length;
  world.clock(3601);                                          // the hour of the pass is over
  await expect.poll(() => open.got.some((frame) => frame.startsWith('{"t":"locked"') && frame.includes('"login"')) || open.socket.isClosed()).toBe(true);
  const before_reload = let_in();
  await desk.reload();                                        // with all it kept, the browser is let in no more
  await expect(form(desk)).toBeVisible();
  await desk.waitForTimeout(5000);
  expect(let_in()).toBe(before_reload);
});
