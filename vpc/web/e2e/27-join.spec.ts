// Scenario 27 (tests.md 2): a third PC joins with an invitation that mercy made, and every page learns of it; an
// invitation works once and only mercy makes them; a PC that is taken off is gone everywhere and nowhere else.
import { readFileSync } from 'node:fs';
import { join as path } from 'node:path';
import { proven } from './app/steps.ts';
import { form, phoneWithBoth, setLogin, signIn, trustGirni } from './login/steps.ts';
import { byCode, connect, invite, join, kept, listed, loads, takeOff, yourPcs } from './pcs/steps.ts';
import { expect, go, into, open, shown, test, type } from './work/pc.ts';

test.use({ pcs: ['mercy', 'girni'], joined: true, spare: ['lab'] });

const TYPED = '123456:typed-but-not-set';
const ALL = ['girni', 'lab', 'mercy'];

test('a third PC joins: the page loads itself once and shows it, a page that holds a typed text only offers that, and the invitation works once', async ({ world }) => {
  const page = await into(world);
  await connect(world, page, ['girni']);
  const holder = await into(world);
  await yourPcs(holder);
  await holder.getByRole('button', { name: 'New token', exact: true }).click();
  const field = holder.getByLabel('Token of the bot');
  await field.fill(TYPED);
  const line = await invite(world, page);

  const [mine, held] = [loads(page), loads(holder)];
  await join(world, line);
  await expect.poll(() => mine.count, { timeout: 15_000 }).toBe(1);
  await expect(holder.getByText('lab is one of your PCs now. Load again to reach it.')).toBeVisible({ timeout: 15_000 });
  await expect(field).toHaveValue(TYPED);
  await expect.poll(() => listed(page)).toEqual({ config: ALL, manifest: ALL });

  // The browser that made the invitation is connected to the new PC from the start: its PIN is all that it asks.
  await go(page);
  const unlock = page.getByRole('button', { name: 'Unlock lab', exact: true }).first();
  await expect(unlock).toBeVisible();
  await expect(page.getByRole('button', { name: 'Connect lab', exact: true })).toHaveCount(0);
  await unlock.click();
  await world.unlock(page);
  await expect(page.getByRole('button', { name: 'Unlock lab', exact: true })).toHaveCount(0);
  expect([mine.count, held.count]).toEqual([1, 0]);          // never twice, and never a page that holds something

  // The invitation a second time, at another PC.
  await world.admin('girni', 'join', { line, others_use_it: false });
  await expect.poll(async () => (await world.admin<{ joining?: { error?: string } }>('girni', 'status')).joining?.error ?? '', { timeout: 30_000 })
    .toContain('not valid any more');

  // girni makes none: the page sends him to mercy.
  await go(page, 'girni', 'settings', 'pcs', 'add');
  const says = page.getByText('mercy lists all your PCs. Make the invitation there.');
  await proven(world, page, () => says.isVisible());
  await expect(page.getByRole('button', { name: /^Open mercy.s page$/ })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Make an invitation', exact: true })).toHaveCount(0);
});

test('with a web login a signed-in browser gets its pass for the third PC too, and a page with an open terminal only offers to load again', async ({ world }) => {
  const phone = await phoneWithBoth(world);
  await setLogin(world, phone);
  await trustGirni(world);
  const desk = await world.open('mercy', { size: 'desk' });
  let atLab = false;
  desk.on('websocket', (socket) => socket.on('framereceived', ({ payload }) => {
    if (new URL(socket.url()).host === world.about.pcs.lab.host && String(payload).startsWith('{"t":"ready"')) atLab = true;
  }));
  await signIn(desk);
  await expect(form(desk)).toHaveCount(0);

  const term = await byCode(world);
  await term.getByRole('button', { name: 'Unlock mercy', exact: true }).first().click();
  await world.unlock(term);
  await go(term, 'mercy', 'terminal');
  const id = await open(world, term, { title: 'held' });
  await type(term, 'echo held-$((6*7))\n');
  await expect.poll(() => shown(world, id)).toContain('held-42');
  // His page learns at its next connection that mercy has a web login now.
  await phone.reload();
  const line = await invite(world, phone, { login: true });

  const held = loads(term);
  await join(world, line);
  await expect(term.getByText('lab is one of your PCs now. Load again to reach it.')).toBeVisible({ timeout: 15_000 });
  // The signed-in browser is locked, so no topic tells it (`pcs` wants an unlock): it has the list at its next load.
  await desk.reload();
  await expect.poll(() => atLab, { timeout: 30_000 }).toBe(true);
  await expect(form(desk)).toHaveCount(0);
  expect(held.count).toBe(0);
  await term.getByRole('button', { name: 'History', exact: true }).click();
  await expect(term.getByRole('log')).toContainText('held-42');
  await term.getByRole('button', { name: 'Load again', exact: true }).click();
  await expect.poll(() => held.count).toBe(1);
  await expect.poll(async () => (await listed(term)).config).toEqual(ALL);
});

test.describe('taking a PC off the list', () => {
  test.use({ pcs: ['mercy', 'home-office', 'office'], spare: [] });

  test('it is gone on all three, its page answers alone, and the browser keeps nothing of it and all of the others', async ({ world }) => {
    const page = await into(world);
    await connect(world, page, ['home-office', 'office']);
    // "office" is the end of "home-office": neither its name nor its address may take the other's things with it.
    const of = (all: string[]) => all.filter((key) => /pc-office\.|(?<![-a-z])office(?![-a-z])/.test(key));
    const keys = (all: string[]) => all.map((key) => key.split('=')[0]);
    const before = await kept(page);
    expect(of(before)).not.toEqual([]);

    expect(await takeOff(world, page, 'office')).toContain('Taken off the list of mercy and office.');
    await expect.poll(async () => (await listed(page)).config, { timeout: 30_000 }).toEqual(['home-office', 'mercy']);
    const etc = (pc: string) => JSON.parse(readFileSync(path(world.about.pcs[pc].dir, 'pcs.json'), 'utf8')) as { peers: { name: string }[]; others: { name: string }[] };
    await expect.poll(() => etc('office').peers, { timeout: 30_000 }).toEqual([]);
    // The others hear of the list from the listing PC every 5 minutes, or at a new connection (contracts 27.4).
    await world.off('home-office');
    await world.on('home-office');
    await expect.poll(() => [...etc('home-office').peers, ...etc('home-office').others].map(({ name }) => name), { timeout: 30_000 }).toEqual(['mercy']);
    const alone = await world.open('office', { size: 'desk' });
    expect((await listed(alone)).config).toEqual(['office']);

    await page.reload();
    await expect(page.getByRole('button', { name: 'home-office', exact: true })).toBeVisible();
    expect(keys(await kept(page))).toEqual(expect.arrayContaining(keys(before.filter((key) => !of([key]).length))));
    await expect.poll(async () => of(await kept(page))).toEqual([]);
  });
});

test.describe('the PC that lists all is taken off at another one', () => {
  test.use({ pcs: ['mercy', 'girni', 'lab'], spare: [] });

  test('girni says that the PC which listed its PCs is gone', async ({ world }) => {
    const page = await byCode(world, 'girni');
    await takeOff(world, page, 'mercy', 'girni');
    await yourPcs(page, 'girni');
    await expect(page.getByText('mercy listed your other PCs. Join them again: make an invitation here.')).toBeVisible();
  });
});
