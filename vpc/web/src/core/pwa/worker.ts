import { lockEverything } from '../act/lockAll.ts';
import { getConfig, getLinks } from '../state/app.ts';
import { firstPath, go } from '../state/nav.ts';
import { inTelegram } from '../telegram/telegram.ts';
import type { PcName } from '../types/pc.ts';

/** `sw.js` stands once for each PC, because one registration takes the key of one sender (contracts 19.2). */
const scopeOf = (pc: PcName): string => (pc === getConfig().pc ? '/' : `/push/${encodeURIComponent(pc)}/`);
const LIMIT_MS = 15_000;

export const workersWork = (): boolean => !inTelegram && 'serviceWorker' in navigator;

/** The registration of this PC with a worker that runs. A browser that hangs on an old request must not hold up the page for ever. */
export async function workerFor(pc: PcName): Promise<ServiceWorkerRegistration> {
  const { serviceWorker } = navigator;
  const scope = scopeOf(pc);
  const known = await serviceWorker.getRegistration(scope);
  // Asked for a scope it does not know, a browser names the one around it.
  if (known?.active && new URL(known.scope).pathname === scope) return known;
  let timer = 0;
  const late = new Promise<never>((_, fail) => {
    timer = window.setTimeout(() => fail(new Error('The browser did not start its part for notifications. Load the page again.')), LIMIT_MS);
  });
  try {
    return await Promise.race([late, serviceWorker.register('/sw.js', { scope, updateViaCache: 'none' }).then(running)]);
  } finally {
    clearTimeout(timer);
  }
}

function running(registration: ServiceWorkerRegistration): Promise<ServiceWorkerRegistration> | ServiceWorkerRegistration {
  const worker = registration.installing ?? registration.waiting;
  if (registration.active || !worker) return registration;
  return new Promise((done, fail) => {
    worker.addEventListener('statechange', () => {
      if (worker.state === 'activated') done(registration);
      else if (worker.state === 'redundant') fail(new Error('The browser could not start its part for notifications.'));
    });
  });
}

/** Only in a browser: Telegram's window has neither an offline page nor notifications. */
export async function startWorker(): Promise<void> {
  if (!workersWork()) return;
  navigator.serviceWorker.addEventListener('message', ({ data, ports }) => {
    if (data?.t !== 'open') return;
    ports[0]?.postMessage(true);                 // without this the worker takes the page for one that hears nothing, and loads it anew
    openAddress(data.to);
  });
  try {
    // The PC may have been updated while the app was closed: the offline page then still has the old names and colours.
    (await workerFor(getConfig().pc)).active?.postMessage({ t: 'renew' });
  } catch { /* the page works without it; only the offline page is missing */ }
}

/** A PC that is not his any more leaves no worker here. Only its own registration: a browser names the one around an unknown scope. */
export async function dropWorker(pc: PcName): Promise<void> {
  if (!workersWork()) return;
  const scope = `/push/${encodeURIComponent(pc)}/`;
  const known = await navigator.serviceWorker.getRegistration(scope);
  if (known && new URL(known.scope).pathname === scope) await known.unregister();
}

/** The PC has another version: the workers look for a new file, and the offline page gets the present names. */
export async function renewWorkers(): Promise<void> {
  if (!workersWork()) return;
  const all = await navigator.serviceWorker.getRegistrations();
  await Promise.allSettled(all.map((one) => one.update()));
  all.find(({ scope }) => new URL(scope).pathname === '/')?.active?.postMessage({ t: 'renew' });
}

type LaunchQueue = { setConsumer: (consumer: (launch: { targetURL?: string }) => void) => void };
const OPENING_MS = 3000;

/**
 * On a computer a shortcut of the installed app comes to the window that is open (`launch_handler` in the manifest), which has to go there
 * itself. The launch that opened this window is told too; the page is there already.
 */
export function followLaunches(): void {
  const began = Date.now();
  const opened = window.location.href;
  (window as { launchQueue?: LaunchQueue }).launchQueue?.setConsumer(({ targetURL }) => {
    if (targetURL && !(targetURL === opened && Date.now() - began < OPENING_MS)) openAddress(targetURL);
  });
}

/**
 * A tap on a notification while the app is open: its page, without loading anything anew. What stands in it is a stranger's text: a page
 * that this app knows, or Home. An address never runs anything; `view=lock` only opens the question.
 */
export function openAddress(to: unknown): void {
  let address: URL;
  try { address = new URL(String(to)); } catch { return; }
  if (address.origin !== window.location.origin) return;
  go(firstPath(address.search, getLinks().map((link) => link.pc.name)));
  if (address.searchParams.get('view') === 'lock') void lockEverything();
}
