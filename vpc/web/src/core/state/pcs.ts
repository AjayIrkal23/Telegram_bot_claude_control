/**
 * The list of his PCs (contracts 30.5). Each PC writes it into its `config.json`; topic `pcs` says when to look there
 * again. Another list, or another name in it, means that the page loads itself again: at once, or at his tap while
 * something is held.
 */
import { unb64u } from '../lib/bytes.ts';
import type { Keyring } from '../net/keyring.ts';
import { dropWorker, renewWorkers } from '../pwa/worker.ts';
import { loadAgain } from '../shell/newBuild.ts';
import type { Config, Pc } from '../types/pc.ts';
import type { PcsTopic } from '../types/pcs.ts';
import { findLink, getConfig } from './app.ts';
import { holds } from './hold.ts';
import { keep } from './keep.ts';
import { store } from './store.ts';

export const usePcList = (): Pc[] => getConfig().pcs;

/** What stands at the top while he has something that a reload would lose. */
export const listNews = store<{ text: string; load: () => void } | null>(null);

/** Until when an invitation that was made on this device holds: this device alone is connected to the PC that joins (27.5). */
export const INVITED = 'vpc.invited';
/** How long an invitation is good (contracts 27.3): what says when the one of this device was made. */
export const INVITE_S = 86_400;
/** For which list this window has loaded itself already: never twice for the same one. */
const KEY = 'vpc.list';
/** Which PCs there are and what they are called: the page loads anew for another PC and for another name (27.8). */
const listed = (pcs: { host: string; name?: string }[]) => pcs.map(({ host, name }) => `${host}=${name}`).sort().join(' ');

/** A list read in full: every PC with its address and name, the one of this page among them. */
const readable = ({ pc, pcs }: Config) => Array.isArray(pcs) && pcs.every((one) => one.host && one.name) && pcs.some((one) => one.name === pc);

/**
 * Nothing stays of a PC that is not on the list any more. One that is only offline stands on it. A page with `home` lists
 * its own PC alone, so it says nothing about the others (contracts 27.1).
 */
export async function forgetGone(keys: Keyring, list: Config): Promise<void> {
  if (list.home || !readable(list)) return;
  for (const [host, noted] of await keys.kept()) {
    if (list.pcs.some((one) => one.host === host)) continue;
    const name = noted || getConfig().pcs.find((one) => one.host === host)?.name;
    // A name that another PC has now: what is kept under it is that one's.
    const own = name && !list.pcs.some((one) => one.name === name) ? name : null;
    await keys.forget({ host, name: own ?? host } as Pc);
    if (own) await dropWorker(own).catch(() => {});
  }
}

export function watchPcs(keys: Keyring): void {
  // Also at the start: the list may have changed while the app was closed. Done before a key goes to a PC that joined.
  const cleared = forgetGone(keys, getConfig()).catch(() => {});
  const serving = findLink(getConfig().pc);
  if (!serving) return;
  const topic = serving.topic('pcs');
  let said = '';
  topic.subscribe(() => {
    const data = topic.get().data as PcsTopic | null;
    const now = data?.peers && listed(data.me ? [data.me, ...data.peers] : data.peers);
    if (now === undefined || now === said) return;
    said = now;
    // The list could not be read: the next news asks again.
    void cleared.then(() => connectJoined(keys, data!)).catch(() => {}).then(() => compare(keys)).then((read) => { if (!read) said = ''; });
  });
}

/**
 * The PC that joined with an invitation of this browser took over its key: it is connected from the start, and its own key
 * is pinned as the PC that the browser already trusts tells it. A PC that does not accept this page is left out.
 */
export async function connectJoined(keys: Keyring, { peers }: PcsTopic): Promise<void> {
  const until = Number(keep.getItem(INVITED) || 0);
  if (!until) return;
  const here = await keys.pairing(getConfig().pcs.find(({ name }) => name === getConfig().pc)!.host);
  if (!here?.own) return;
  for (const peer of peers) {
    // The one that joined with that invitation, also when this page is opened after it has, or a day later.
    const since = peer.since ?? 0;
    if (peer.page === 'none' || since < until - INVITE_S || since > until || await keys.pairing(peer.host)) continue;
    await keys.keep(peer.host, { ...here, rootPub: unb64u(peer.root_pub) });
    // A page that was loaded with it in its list has found nothing kept for it a moment ago.
    const name = getConfig().pcs.find(({ host }) => host === peer.host)?.name;
    if (name) void findLink(name)?.retry();
  }
}

/** False: the list could not be read. */
async function compare(keys: Keyring): Promise<boolean> {
  let fresh: Config | null;
  try {
    fresh = await (await fetch('/config.json', { cache: 'no-store' })).json() as Config;
  } catch {
    return false;
  }
  if (!fresh || !readable(fresh)) return false;
  const loaded = getConfig().pcs;
  const list = listed(fresh.pcs);
  if (list === listed(loaded)) { listNews.set(null); return true; }
  await forgetGone(keys, fresh).catch(() => {});
  if (sessionStorage.getItem(KEY) === list) return true;
  const joined = fresh.pcs.find((pc) => !loaded.some(({ host }) => host === pc.host));
  const gone = loaded.find((pc) => !fresh.pcs.some(({ host }) => host === pc.host));
  const renamed = loaded.find((pc) => fresh.pcs.some(({ host, name }) => host === pc.host && name !== pc.name));
  const load = async () => {
    sessionStorage.setItem(KEY, list);
    await renewWorkers().catch(() => {});       // the offline page gets the new names too
    loadAgain();
  };
  if (!holds.get()) { await load(); return true; }
  let text = `${gone?.name ?? 'A PC'} is no longer one of your PCs.`;
  if (renamed) text = `${renamed.name} is called ${fresh.pcs.find(({ host }) => host === renamed.host)!.name} now. Load again to see it.`;
  if (joined) text = `${joined.name} is one of your PCs now. Load again to reach it.`;
  listNews.set({ text, load: () => void load() });
  return true;
}
