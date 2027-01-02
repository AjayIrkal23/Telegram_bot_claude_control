// Scenario 17 (tests.md 2): notifications, with the push service of the test in place of Google's (e2e/app/push.ts).
// A long command in a terminal stands for the "61 s job of root": with `exec: "record"` a job of root ends at once.
import type { Page } from '@playwright/test';
import { paired, proven } from './app/steps.ts';
import { answer, auditLog, devicesFile, handOver, origin, pushed, rung, standIn, subscriptions, tap } from './app/push.ts';
import { expect, go, open, test, type World } from './work/pc.ts';

test.use({ pcs: ['mercy', 'girni'] });

const toggle = (page: Page, pc: string) => page.getByRole('switch', { name: `Notifications of ${pc}`, exact: true });
const newPin = (world: World) => world.admin('mercy', 'pin', { new_pin: world.about.pin });
const WRONG = (pin: string) => [...pin].map((digit) => String((Number(digit) + 1) % 10)).join('');

/** "This app": the section of the notifications, with the rows of both PCs. */
async function section(world: World, page: Page, pc: string) {
  await go(page);
  await go(page, 'mercy', 'settings', 'app');
  const locked = page.getByRole('button', { name: new RegExp(`Unlock ${pc} to see and change it`) });
  await proven(world, page, async () => {
    if (await locked.isVisible() && !await page.getByRole('dialog').count()) await locked.click({ timeout: 1000 }).catch(() => {});
    return toggle(page, pc).isVisible();
  });
}

/** His phone, connected to both PCs, with notifications switched on for both at a tap. */
async function subscribed(world: World) {
  const phone = await paired(world, await world.open('mercy'), 'mercy', ['girni']);
  await standIn(world, phone);
  await phone.reload();
  for (const pc of ['mercy', 'girni']) {
    await section(world, phone, pc);
    await toggle(phone, pc).click();
    await proven(world, phone, () => toggle(phone, pc).isChecked());
  }
  return phone;
}

test('switched on for both PCs in one page: two registrations and two keys, each PC holds its own, the log neither address nor auth, and the test arrives', async ({ world }) => {
  const phone = await subscribed(world);
  const held = await subscriptions(phone);
  expect(Object.keys(held).sort()).toEqual(['/', '/push/girni/']);
  expect(held['/'].key).not.toBe(held['/push/girni/'].key);
  expect(await phone.evaluate(async () => (await navigator.serviceWorker.getRegistrations()).length)).toBe(2);
  for (const [pc, scope] of [['mercy', '/'], ['girni', '/push/girni/']]) {
    expect(devicesFile(world, pc)).toContain(held[scope].endpoint);
    const log = auditLog(world, pc);
    expect(log).toContain('push.set');                                       // the log was read, and it says what was done
    for (const secret of [held[scope].endpoint.split('/').at(-1)!, held[scope].keys.auth]) expect(log).not.toContain(secret);
  }

  await section(world, phone, 'mercy');
  await phone.getByRole('button', { name: 'Send a test', exact: true }).first().click();
  await expect(phone.getByText(/^Sent\. Did it arrive\?/)).toBeVisible();
  const test_ = (await pushed(world)).at(-1)!;
  expect(test_.endpoint).toBe(held['/'].endpoint);
  expect(await handOver(world, phone, '/', test_.text)).toMatchObject({ title: 'mercy', body: 'This is a test from mercy.' });
});

test('a fourth wrong PIN is silent and the fifth is one push and one silent message; a service that fails lets the chat ring; after Remove never', async ({ world }) => {
  const phone = await subscribed(world);
  const thief = await world.open('mercy', { size: 'desk' });
  await world.pairByCode(thief, 'mercy');
  await expect.poll(async () => (await pushed(world)).length).toBeGreaterThan(0);       // that a browser was connected
  await thief.waitForTimeout(1500);
  const base = { push: (await pushed(world)).length, chat: rung(world).length };
  const tries = () => auditLog(world).split('\n').filter((line) => line.includes('"unlock_fail","detail":{"by":"pin"')).length;

  await thief.getByRole('button', { name: 'Unlock mercy', exact: true }).first().click();
  const sheet = thief.getByRole('dialog', { name: 'Unlock mercy' });
  for (let turn = 1; turn <= 5; turn++) {
    for (const digit of WRONG(world.about.pin)) await sheet.getByRole('button', { name: digit, exact: true }).click();
    await sheet.getByRole('button', { name: 'Unlock mercy', exact: true }).click();
    await expect.poll(tries).toBe(turn);
    if (turn === 4) {
      await thief.waitForTimeout(1500);
      expect([(await pushed(world)).length, rung(world).length]).toEqual([base.push, base.chat]);
    }
  }
  await expect.poll(async () => (await pushed(world)).length).toBe(base.push + 1);
  expect((await pushed(world)).at(-1)!.note.body).toContain('5 wrong PINs');
  await expect.poll(() => rung(world).slice(base.chat)).toEqual([{ text: expect.stringContaining('5 wrong PINs'), silent: true }]);

  // The service fails once, then forgets the browser: each time the chat rings. A newly connected browser is the matter
  // of access here: a new PIN would lock everything, which ends the subscriptions by itself.
  const said = () => rung(world).filter(({ text }) => text.includes('New device:'));
  const connect = async () => {
    const one = await world.open('mercy', { size: 'desk' });
    await world.pairByCode(one, 'mercy');
    await one.context().close();
  };
  const held = (await subscriptions(phone))['/'];
  const taken = async () => (await pushed(world)).filter(({ endpoint }) => endpoint === held.endpoint).length;
  const before = await taken();
  const first = said().length;
  for (const [turn, status] of [500, 410].entries()) {
    await answer(world, status);
    await connect();
    await expect.poll(() => said().length).toBe(first + turn + 1);
    expect(said().at(-1)!.silent).toBe(false);
  }
  expect(await taken()).toBe(before);
  await expect.poll(() => devicesFile(world)).not.toContain(held.endpoint);          // a forgotten browser is dropped

  // The next look at the page hands it in again; removed, this browser hears nothing more.
  await section(world, phone, 'mercy');
  await expect.poll(() => devicesFile(world)).toContain(held.endpoint);
  const { rows } = await world.admin<{ rows: { id: string; phone: boolean }[] }>('mercy', 'devices');
  await world.admin('mercy', 'remove', { device: rows.find((row) => row.phone)!.id });
  await connect();
  await expect.poll(() => said().length).toBe(first + 3);
  expect(said().at(-1)!.silent).toBe(false);
  await phone.waitForTimeout(1500);
  expect(await taken()).toBe(before);
});

test('a long command is pushed and not in the chat, quiet in quiet hours; a tap opens Activity with a terminal open; Lock everything asks first and ends them', async ({ world }) => {
  const phone = await subscribed(world);
  await section(world, phone, 'mercy');
  await phone.getByRole('switch', { name: 'Quiet hours', exact: true }).first().click();
  const at = (hours: number) => new Date(Date.now() + hours * 3_600_000).toTimeString().slice(0, 5);
  await phone.getByLabel('From', { exact: true }).first().fill(at(-1));
  await phone.getByLabel('To', { exact: true }).first().fill(at(2));
  await phone.getByRole('button', { name: 'Save', exact: true }).click();
  await expect.poll(() => devicesFile(world)).toContain(at(-1).slice(0, 3));

  await go(phone, 'mercy', 'terminal');
  const id = await open(world, phone);
  world.clock(31);                                                          // vpc-agent asks every 30 s what is wanted
  await phone.waitForTimeout(2500);
  const line = phone.getByPlaceholder('Type a command here');               // a phone types into the line below
  await line.fill('sleep 15');
  await line.press('Enter');
  await expect(phone.getByText(/^sleep · /).first()).toBeVisible();
  await go(phone);                                                          // nobody looks
  world.clock(11);
  await phone.waitForTimeout(2500);
  world.clock(61);                                                          // a minute, while the command still runs
  const ended = async () => (await pushed(world)).filter(({ note }) => note.body.includes('has ended'));
  await expect.poll(async () => {
    world.clock(11);
    await phone.waitForTimeout(1500);
    return (await ended()).length;
  }, { timeout: 30_000 }).toBe(1);
  expect((await ended())[0].note).toMatchObject({ body: expect.stringMatching(/^sleep in .* has ended\.$/), silent: true });
  expect(rung(world).filter(({ text }) => text.includes('has ended'))).toHaveLength(0);
  // Quiet hours do not shut up a matter of access: a newly connected browser (a new PIN would end the subscriptions).
  const earlier = (await pushed(world)).length;
  const one = await world.open('mercy', { size: 'desk' });
  await world.pairByCode(one, 'mercy');
  await one.context().close();
  const connected = async () => (await pushed(world)).slice(earlier).find(({ note }) => note.body.startsWith('New device:'));
  await expect.poll(connected).toBeTruthy();
  const access = (await connected())!;
  expect(access.note.silent).toBe(false);
  expect(access.note.actions?.map(({ action }) => action)).toEqual(['lock']);

  // A terminal is open: the tap goes to Activity in this page, which is not loaded anew.
  await go(phone, 'mercy', 'terminal', id);
  await expect(phone.locator('.xterm-screen:visible')).toBeVisible();
  await phone.evaluate(() => { (window as { mark?: string }).mark = 'still here'; });
  const activity = JSON.stringify({ web_push: 8030, notification: {
    title: 'mercy', body: 'Upgrade 12 packages has ended.', lang: 'en', navigate: `${origin(world)}/?pc=mercy&view=activity`, tag: 'mercy:job:1' } });
  await handOver(world, phone, '/', activity);
  await tap(phone.context(), '/');
  await expect(phone.getByRole('heading', { name: 'Activity' })).toBeVisible();
  expect(await phone.evaluate(() => (window as { mark?: string }).mark)).toBe('still here');

  // Lock everything on the notification asks, and locks nothing before the tap on its question.
  const held = (await subscriptions(phone))['/'];
  const locks = () => auditLog(world).split('\n').filter((line) => line.includes('"lock_all"')).length;
  const locked = locks();                                                  // the start of the stack locked once already
  await handOver(world, phone, '/', access.text);
  await tap(phone.context(), '/', 'lock');
  const question = phone.getByRole('dialog').filter({ hasText: 'Lock everything on mercy and girni?' });
  await expect(question).toBeVisible();
  await phone.waitForTimeout(1500);
  expect(locks()).toBe(locked);
  expect(devicesFile(world)).toContain(held.endpoint);
  await question.getByRole('button', { name: 'Lock everything', exact: true }).click();
  await expect.poll(() => devicesFile(world)).not.toContain(held.endpoint);

  // Nothing is sent until the next unlock; then it works again without another tap on a switch.
  const count = (await pushed(world)).length;
  const rang = () => rung(world).filter(({ text }) => text.includes('The PIN of mercy was'));
  const chats = rang().length;
  await newPin(world);
  await expect.poll(() => rang().length).toBe(chats + 1);
  expect(rang().at(-1)!.silent).toBe(false);
  expect((await pushed(world)).length).toBe(count);
  await section(world, phone, 'mercy');
  await expect.poll(() => devicesFile(world)).toContain(held.endpoint);
  await expect(toggle(phone, 'mercy')).toBeChecked();
  await phone.getByRole('button', { name: 'Send a test', exact: true }).first().click();
  await expect.poll(async () => (await pushed(world)).at(-1)!.note.body).toBe('This is a test from mercy.');
});
