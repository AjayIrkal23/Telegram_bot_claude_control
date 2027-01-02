/**
 * Signing in and out of the web login (contracts 25, 30.5). The password goes to the PC whose page this is; the others
 * let this browser look with its passes (net/pass.ts).
 */
import { useEffect } from 'react';
import { inTelegram } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import { findLink, getConfig, getLinks } from './app.ts';
import { useLinkState } from './hooks.ts';

export const signInEverywhere = (user: string, password: string, own: boolean, code?: string): Promise<void> =>
  findLink(getConfig().pc)!.signIn(user, password, own, code);

const names = (links: Link[]) => new Intl.ListFormat('en-GB').format(links.map((link) => link.pc.name));

/**
 * At every PC that is connected, also while it is locked. `everywhere`: every browser that came in with the password too.
 * Gives what to say about it: a PC that could not be asked is named, or he would take it for signed out there (25.5).
 */
export async function signOut(everywhere: boolean): Promise<[words: string, kind: 'info' | 'warn']> {
  const connected = getLinks().filter((link) => ['ready', 'locked'].includes(link.get().state));
  // Nobody to ask is not "signed out": the PC of this page is asked all the same and says that it is not connected.
  const asked = connected.length ? connected : [findLink(getConfig().pc)!];
  // Looked at before the asking: the answer changes what a link says. A closed door for browsers lets this one in again later.
  const away = getLinks().filter((link) => !asked.includes(link)
    && (['offline', 'connecting'].includes(link.get().state) || link.get().refusal?.code === 'door_closed'));
  const answers = await Promise.allSettled(asked.map((link) => link.root('auth.signout', everywhere ? { everywhere } : {})));
  const failed = answers.find((answer): answer is PromiseRejectedResult => answer.status === 'rejected');
  if (failed) throw failed.reason;
  if (!away.length) return ['Signed out.', 'info'];
  const [is, back] = away.length > 1 ? ['are', 'they are'] : ['is', 'it is'];
  return [`Signed out of ${names(asked)}. ${names(away)} ${is} not connected; sign out there when ${back} back.`, 'warn'];
}

/** `form`: the name and password are asked here. `other-pc`: a shared PC, whose password is typed at his own one. */
export function useLoginPage(): 'form' | 'other-pc' | null {
  const { pc, home } = getConfig();
  const link = findLink(pc);
  const { state, refusal, number, control, lookUntil, loginOffered } = useLinkState(pc);
  useEffect(() => { if (!inTelegram && state === 'unpaired') void link?.offer(); }, [link, state]);
  if (inTelegram || !link || number) return null;
  // Out: not known here (also after he signed out), or signed in once and now neither looking nor controlling.
  const out = (state === 'unpaired' && (!refusal || ['unknown_device', 'revoked'].includes(refusal.code)))
    || (state === 'locked' && !control && lookUntil === null);
  if (!out) return null;
  return home ? 'other-pc' : loginOffered ? 'form' : null;
}
