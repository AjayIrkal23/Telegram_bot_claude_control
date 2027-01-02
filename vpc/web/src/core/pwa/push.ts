import { runAct } from '../act/runAct.tsx';
import { b64u, unb64u, utf8 } from '../lib/bytes.ts';
import { sha256 } from '../lib/crypto.ts';
import { asVpcError, cancelled, VpcError } from '../net/error.ts';
import { installed } from '../shell/install.ts';
import { toast } from '../state/overlays.ts';
import { store } from '../state/store.ts';
import { inTelegram, platform } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import type { PcName } from '../types/pc.ts';
import { workerFor } from './worker.ts';

/** The answer of `push.get` (contracts 19.3). `kinds` is null while notifications of this PC were never switched on here. */
export type PushChoice = {
  key: string; sub: string | null; kinds: string[] | null; quiet: string; all: { kind: string; on: boolean }[];
};
/** What is known of one PC. `choice` null: it gives this device none, or has not said yet. `again`: the browser wants a tap for it. */
export type PushHere = { choice: PushChoice | null; again: boolean };

export const pushes = store<Record<PcName, PushHere>>({});
const UNKNOWN: PushHere = { choice: null, again: false };
const keep = (pc: PcName, here: Partial<PushHere>) => pushes.set((all) => ({ ...all, [pc]: { ...(all[pc] ?? UNKNOWN), ...here } }));

/**
 * Whether this window can get notifications, and if not, why. `install`: an iPhone gives them to installed apps only; `none`: this browser
 * has none at all; `blocked`: he, or the phone, has said no.
 */
export type PushWay = 'ok' | 'blocked' | 'install' | 'none' | 'telegram';
export function pushWay(): PushWay {
  if (inTelegram) return 'telegram';
  if (platform === 'ios' && !installed()) return 'install';
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return 'none';
  return Notification.permission === 'denied' ? 'blocked' : 'ok';
}

const ask = async (link: Link): Promise<PushChoice> => {
  const choice = await runAct(link, 'push.get', {}, { quiet: true }) as PushChoice;
  keep(link.pc.name, { choice });
  return choice;
};

/** The browser's subscription with the key of this PC: the one that is there, or a new one. */
async function subscription(pc: PcName, key: string): Promise<PushSubscription> {
  const { pushManager } = await workerFor(pc);
  const there = await pushManager.getSubscription();
  const used = there?.options.applicationServerKey;
  if (there && (!used || b64u(used) === key)) return there;
  await there?.unsubscribe();                              // of another key: this PC was installed anew
  return pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: unb64u(key) });
}

const mark = async (endpoint: string) =>
  Array.from((await sha256(utf8(endpoint))).slice(0, 8), (byte) => byte.toString(16).padStart(2, '0')).join('');

/** Tells the PC what he wants to hear, and where when it does not know that yet. The address goes sealed to vpc-root. */
async function handIn(link: Link, choice: PushChoice, change: { kinds: string[]; quiet?: string }, sub: PushSubscription): Promise<void> {
  const known = choice.sub === await mark(sub.endpoint);
  const secret = { endpoint: sub.endpoint, p256dh: b64u(sub.getKey('p256dh')!), auth: b64u(sub.getKey('auth')!) };
  keep(link.pc.name, { choice: await runAct(link, 'push.set', change, known ? { quiet: true } : { quiet: true, secret }), again: false });
}

/** One thing at a time for each PC: an unlock and his tap may come together. */
const turns = new Map<PcName, Promise<unknown>>();
function inTurn<T>(link: Link, work: () => Promise<T>): Promise<T> {
  const mine = (turns.get(link.pc.name) ?? Promise.resolve()).then(work, work);
  turns.set(link.pc.name, mine.catch(() => {}));
  return mine;
}

/**
 * After every unlock (contracts 19.7). Lock everything, a push service that forgot the browser and a new key of the PC all end a
 * subscription; here it comes back by itself. Never the first one: that takes his tap.
 */
export const renewPush = (link: Link): Promise<void> => inTurn(link, async () => {
  if (pushWay() !== 'ok') return;
  try {
    const choice = await ask(link);
    // A browser takes its yes back by itself, too, from pages that he does not open for long.
    keep(link.pc.name, { again: Boolean(choice.kinds) && Notification.permission !== 'granted' });
    if (!choice.kinds || Notification.permission !== 'granted') return;
    const sub = await subscription(link.pc.name, choice.key);
    if (choice.sub !== await mark(sub.endpoint)) await handIn(link, choice, { kinds: choice.kinds }, sub);
  } catch (error) {
    // A VpcError: not for this device, or the PC has gone, and the next unlock tries again. Anything else came from the browser.
    if (!(error instanceof VpcError)) keep(link.pc.name, { again: true });
  }
});

/** At his tap. The question of the browser comes first: some take it only right after a tap. False: he said no there. */
export async function askBrowser(): Promise<boolean> {
  const said = await Notification.requestPermission();
  pushes.set((all) => ({ ...all }));                       // the page looks again whether it is blocked now
  return said === 'granted';
}

export const switchOn = (link: Link): Promise<void> => inTurn(link, async () => {
  const choice = await runAct(link, 'push.get') as PushChoice;                 // opens the unlock sheet when it has to
  const kinds = choice.kinds ?? choice.all.filter(({ on }) => on).map(({ kind }) => kind);
  try {
    await handIn(link, choice, { kinds }, await subscription(link.pc.name, choice.key));
  } catch (error) {
    const known = asVpcError(error);
    const said = error instanceof VpcError ? known.msg : error instanceof DOMException && error.name === 'NotAllowedError'
      ? 'The browser did not allow it. Tap once more.' : `The browser could not do it: ${known.msg}`;
    keep(link.pc.name, { choice });
    toast(said, 'warn', link.pc.name);
    throw new VpcError(known.code, said);
  }
});

/** One kind on or off, or the quiet hours. What else holds is read when its turn comes: of two taps in a row both have to stay. */
export const choose = (link: Link, change: { kind: string; on: boolean } | { quiet: string }): Promise<void> => inTurn(link, async () => {
  const choice = pushes.get()[link.pc.name]?.choice;
  if (!choice) throw cancelled();
  const kinds = choice.kinds ?? [];
  const next = 'quiet' in change ? { kinds, quiet: change.quiet }
    : { kinds: change.on ? [...new Set([...kinds, change.kind])] : kinds.filter((one) => one !== change.kind) };
  keep(link.pc.name, { choice: await runAct(link, 'push.set', next) });
});

/** Off on the PC first: a browser that keeps an address of no use harms nobody. */
export const switchOff = (link: Link): Promise<void> => inTurn(link, async () => {
  await runAct(link, 'push.off');
  await ask(link);
  keep(link.pc.name, { again: false });
  await (await (await workerFor(link.pc.name)).pushManager.getSubscription())?.unsubscribe();
});

/** Null: the push service has taken it. Else what went wrong, in one sentence. */
export async function sendTest(link: Link): Promise<string | null> {
  try {
    await runAct(link, 'push.test', {}, { quiet: true });
    return null;
  } catch (error) {
    await renewPush(link);
    return `${asVpcError(error).msg || 'It could not be sent.'} Try once more; if it says the same, switch ${link.pc.name} off and on here.`;
  }
}
