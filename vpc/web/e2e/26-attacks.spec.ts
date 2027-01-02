// Scenario 26 (tests.md 2): attacks on the web login. Under 400 wrong tries from 50 addresses strangers hear "busy" while
// his code, his number and his known browser get through; a recorded, altered or old message opens nothing; girni keeps
// nothing of the password. A pass for another PC or from girni's key: vpc/tests/test_login_attacks.py, same stack.
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import type { Page } from '@playwright/test';
import { allowByNumber, proven } from './app/steps.ts';
import { form, kept, PASSWORD, phoneWithBoth, setLogin, signIn, trustGirni, USER } from './login/steps.ts';
import { yes } from './pc/ask.ts';
import { expect, test, type World } from './world.ts';
import { go } from './work/pc.ts';

const WRONG = 'another long sentence 4711';
const SHUT = /Too many tries\.|New places cannot sign in with the password/;

const guess = (world: World, tries: number, password: string) => world.tell<Record<string, number>>({ do: 'guess', tries, password });
const told = (world: World) => world.sent().filter(({ text }) => String(text ?? '').includes('Somebody is trying passwords'));

/** What the PC answers on a new socket to a message that was recorded before; 'closed' when it says nothing. */
const replay = (page: Page, host: string, frame: string) => page.evaluate(([url, message]) => new Promise<string>((done) => {
  const socket = new WebSocket(url);
  let greeted = false;
  socket.onmessage = ({ data }) => { if (greeted) { done(String(data)); socket.close(); } else { greeted = true; socket.send(message); } };
  socket.onclose = socket.onerror = () => done('closed');
}), [`wss://${host}/ws/rpc`, frame]);

test('under 400 wrong tries strangers hear busy; his code and his number get in, and after "Not me" the code opens nothing', async ({ world }) => {
  const phone = await phoneWithBoth(world);
  await setLogin(world, phone);
  const known = await world.open('mercy', { size: 'desk' });
  await signIn(known);
  await expect(form(known)).toHaveCount(0);

  expect(await guess(world, 200, WRONG)).toEqual({ wrong_login: 60, busy: 140 });
  await expect.poll(() => told(world).length).toBe(1);
  // His browser that signed in before is not shut out.
  await known.getByRole('button', { name: 'Sign out', exact: true }).click();
  await known.getByRole('dialog').getByRole('button', { name: 'Sign out', exact: true }).click();
  await signIn(known);
  await expect(form(known)).toHaveCount(0);

  // [Let a new browser try for 10 minutes] on the phone shows a code. The page reads how the login stands as he opens it.
  await go(phone, 'mercy', 'overview');
  await go(phone, 'mercy', 'settings', 'app');
  const allow = phone.getByRole('button', { name: 'Allow', exact: true });
  const note = phone.getByText(/Type this code in the new browser: \d{4} \d{4}/);
  await proven(world, phone, () => allow.isVisible());
  await allow.click();
  await yes(phone, /Let new browsers try/);                       // it asks first
  await proven(world, phone, () => note.isVisible());
  const code = (await note.textContent())!.match(/(\d{4}) (\d{4})/)!.slice(1).join('');

  const late = await world.openFrom('127.0.5.6', 'mercy');       // another of his, which types the code only later
  await signIn(late);
  await expect(late.getByRole('alert')).toContainText(SHUT);
  const stranger = await world.openFrom('127.0.5.5', 'mercy');
  await signIn(stranger);
  await expect(stranger.getByRole('alert')).toContainText(SHUT);
  await stranger.getByLabel('Code from your phone').fill(code);
  await signIn(stranger);
  await expect(form(stranger)).toHaveCount(0);
  // The attackers have no code: even the right password does not let them in, and he is told no second time.
  expect(await guess(world, 200, PASSWORD)).toEqual({ busy: 200 });
  expect(told(world)).toHaveLength(1);

  // And by number, from yet another place, while unknown places are shut.
  const numbered = await world.openFrom('127.0.5.7', 'mercy');
  await numbered.getByRole('button', { name: 'Another way in', exact: true }).click();
  await numbered.getByRole('button', { name: 'No code at hand? Connect by number', exact: true }).click();
  await numbered.getByRole('button', { name: 'Connect this browser', exact: true }).click();
  const shown = numbered.getByLabel(/^Number \d{4} \d{4}$/);
  await expect(shown).toBeVisible();
  await allowByNumber(world, phone, 'mercy', (await shown.textContent())!.replace(/\D/g, ''));
  await expect(numbered.getByRole('dialog', { name: 'Name this browser' })).toBeVisible();          // it is in

  expect(await world.chat('mercy', 'not_me', { round: kept(world).round })).toEqual({ done: 'now' });
  await expect(form(stranger)).toBeVisible();
  await late.getByLabel('Code from your phone').fill(code);
  await signIn(late);
  await expect(late.getByRole('alert')).toContainText(/lets nobody in|opens nothing/);
  await go(phone, 'mercy', 'overview');
  await go(phone, 'mercy', 'settings', 'app');
  await proven(world, phone, () => phone.getByText('This password lets nobody in any more.').isVisible());
  await expect(phone.getByText('Let a new browser try for 10 minutes')).toHaveCount(0);
});

test('a recorded login, an altered pass and an old one open nothing, and girni keeps neither name nor password nor hash', async ({ world }) => {
  const phone = await phoneWithBoth(world);
  await setLogin(world, phone);
  await trustGirni(world);
  const desk = await world.open('mercy', { size: 'desk' });
  let login = '';
  desk.on('websocket', (socket) => socket.on('framesent', ({ payload }) => { if (String(payload).startsWith('{"t":"login"')) login = String(payload); }));
  // What goes to girni with a pass, as it is or changed on the way; what girni says to it.
  let change: (pass: string) => string = (pass) => pass;
  const passes: string[] = [];
  const answers: string[] = [];
  await desk.routeWebSocket(`wss://${world.about.pcs.girni.host}/ws/rpc`, (page) => {
    const pc = page.connectToServer();
    let asked = false;
    page.onMessage((message) => {
      const frame = JSON.parse(String(message)) as { t: string; pass?: string };
      if (frame.t !== 'auth' || !frame.pass) { pc.send(message); return; }
      passes.push(frame.pass);
      asked = true;
      pc.send(JSON.stringify({ ...frame, pass: change(frame.pass) }));
    });
    pc.onMessage((message) => {
      const frame = JSON.parse(String(message)) as { t: string; code?: string; extra?: { why?: string } };
      if (asked && (frame.t === 'ready' || frame.t === 'refused')) { asked = false; answers.push(frame.t === 'ready' ? 'ready' : `${frame.code} ${frame.extra?.why}`); }
      page.send(message);
    });
  });
  await desk.reload();
  await signIn(desk);
  await expect(form(desk)).toHaveCount(0);
  await expect.poll(() => answers).toContain('ready');

  // The recorded login once more, to mercy from its own page: it was signed for another number of the PC.
  expect(login).not.toBe('');
  expect(await replay(desk, world.about.pcs.mercy.host, login)).toMatch(/"t": ?"refused".*"bad_signature"/);
  // A page of girni's origin sends it, to mercy and to girni: neither lets it in.
  const own = await world.open('girni', { size: 'desk' });
  for (const pc of ['mercy', 'girni']) expect(await replay(own, world.about.pcs[pc].host, login)).toMatch(/^closed$|"t": ?"refused"/);
  await own.close();

  const flip = (pass: string) => `${pass.slice(0, -8)}${pass.at(-8) === 'A' ? 'B' : 'A'}${pass.slice(-7)}`;
  const recorded = passes.at(-1)!;
  change = flip;
  answers.length = 0;
  await desk.reload();
  await expect.poll(() => answers).toContain('pass_refused untrusted');
  expect(answers).not.toContain('ready');
  world.clock(3601);
  change = () => recorded;
  answers.length = 0;
  await desk.reload();
  await expect.poll(() => answers).toContain('pass_refused old');
  expect(answers).not.toContain('ready');

  await world.off('girni');                                  // whatever it keeps is on its disk now
  const stack = dirname(world.about.pcs.girni.dir);
  const files = [
    ...readdirSync(world.about.pcs.girni.dir, { recursive: true, withFileTypes: true }).filter((entry) => entry.isFile()).map((entry) => join(entry.parentPath, entry.name)),
    ...readdirSync(stack).filter((name) => name.startsWith('girni-')).map((name) => join(stack, name)),
  ];
  expect(files.some((path) => path.endsWith('login.json'))).toBe(true);
  expect(files.some((path) => path.endsWith('.log'))).toBe(true);
  const { hash, salt } = kept(world);
  const secrets = [USER, PASSWORD, hash!, salt!];
  expect(files.filter((path) => secrets.some((word) => readFileSync(path).includes(word)))).toEqual([]);
});
