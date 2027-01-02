// What stands in for Google's push service (tests.md 2, notifications without Google): the browser's subscription is made
// by the push service of the test, which opens what vpc-root sends and checks its signature; the text goes to the worker.
import type { Page } from '@playwright/test';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { deliver, tap } from '../../scripts/pwa-checks.mjs';
import { expect, type World } from '../world.ts';

export { tap };

type Note = { title: string; body: string; silent: boolean; navigate: string; actions?: { action: string }[] };
export type Held = { endpoint: string; key: string; keys: { p256dh: string; auth: string } };

export const origin = (world: World, pc = 'mercy') => world.url(pc, '');

/** In the page: PushManager hands out subscriptions of the test's service, kept in localStorage as a browser keeps its own. */
const STAND_IN = `
  const bytes = (text) => Uint8Array.from(atob(text.replaceAll('-', '+').replaceAll('_', '/')), (c) => c.charCodeAt(0)).buffer;
  const key = (scope) => 'test-push:' + new URL(scope).pathname;
  const made = (scope) => {
    const held = JSON.parse(localStorage.getItem(key(scope)) || 'null');
    return held && {
      endpoint: held.endpoint, options: { applicationServerKey: bytes(held.key) }, getKey: (name) => bytes(held.keys[name]),
      unsubscribe: async () => { localStorage.removeItem(key(scope)); return true; },
    };
  };
  Object.defineProperty(ServiceWorkerRegistration.prototype, 'pushManager', { get() {
    const scope = this.scope;
    return {
      getSubscription: async () => made(scope),
      subscribe: async ({ applicationServerKey }) => {
        const sent = btoa(String.fromCharCode(...new Uint8Array(applicationServerKey))).replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '');
        const sub = await window.vpcSubscribe(sent);
        localStorage.setItem(key(scope), JSON.stringify({ ...sub, key: sent }));
        return made(scope);
      },
    };
  } });
`;

/** Before the page is loaded again: notifications allowed, and the subscriptions come from the test. */
export async function standIn(world: World, page: Page) {
  await page.context().grantPermissions(['notifications'], { origin: origin(world) });
  await page.exposeFunction('vpcSubscribe', async (key: string) =>
    (await fetch(`${world.about.push}/new`, { method: 'POST', body: JSON.stringify({ key }) })).json());
  await page.addInitScript(STAND_IN);
}

/** What the push service has taken, oldest first. */
export const pushed = async (world: World) =>
  ((await (await fetch(`${world.about.push}/kept`)).json()) as { endpoint: string; text: string }[])
    .map(({ endpoint, text }) => ({ endpoint, text, note: (JSON.parse(text) as { notification: Note }).notification }));

/** The next requests of vpc-root get these statuses. */
export const answer = (world: World, ...statuses: number[]) => fetch(`${world.about.push}/next`, { method: 'POST', body: JSON.stringify({ statuses }) });

/** The subscriptions of this browser, by the path of the registration's scope. */
export const subscriptions = (page: Page) => page.evaluate(() => Object.fromEntries(Object.keys(localStorage)
  .filter((key) => key.startsWith('test-push:')).map((key) => [key.slice('test-push:'.length), JSON.parse(localStorage[key]) as Held])));

const read = (world: World, pc: string, ...path: string[]) => readFileSync(join(world.about.pcs[pc].dir, 'root', ...path), 'utf8');
export const devicesFile = (world: World, pc = 'mercy') => read(world, pc, 'devices.json');
export const auditLog = (world: World, pc = 'mercy') => readdirSync(join(world.about.pcs[pc].dir, 'root/log'))
  .filter((name) => /^audit-.*\.log$/.test(name)).map((name) => read(world, pc, 'log', name)).join('');

/** The messages of the chat that the bot would have sent. */
export const rung = (world: World) => world.sent().filter(({ method }) => method === 'sendMessage')
  .map(({ text, disable_notification: silent }) => ({ text: String(text), silent: silent === true }));

/** Hands the text of a push to the worker of this scope, as the browser would after decrypting it; what it shows. */
export async function handOver(world: World, page: Page, scope: string, text: string) {
  await page.evaluate(async (at) => {
    for (const one of await (await navigator.serviceWorker.getRegistration(at))!.getNotifications()) one.close();
  }, scope);
  await expect.poll(() => page.evaluate(async (at) => (await (await navigator.serviceWorker.getRegistration(at))!.getNotifications()).length, scope)).toBe(0);
  return deliver({ page, context: page.context(), origin: origin(world) }, scope, text) as Promise<{ title: string; body: string }>;
}
