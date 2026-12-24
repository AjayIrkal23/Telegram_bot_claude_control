import { asVpcError } from '../net/error.ts';
import { getLinks } from '../state/app.ts';
import { toast } from '../state/overlays.ts';
import { askTap } from './ask.tsx';

/** Lock everything: asked once, done on every PC that is connected (security.md 6). It needs no unlock and no PIN. */
export async function lockEverything(): Promise<void> {
  const links = getLinks().filter((link) => link.get().state === 'ready' || link.get().state === 'locked');
  if (!links.length) {
    toast('No PC is connected. In the chat, /lock does the same.', 'warn');
    return;
  }
  const names = links.map((link) => link.pc.name).join(' and ');
  if (!await askTap(null, {
    title: `Lock everything on ${names}?`, does: 'Lock everything', text: 'Screens and terminal views end. Terminals and programs go on running.',
  })) return;
  const failed = (await Promise.all(links.map((link) => link.root('vpc.lock_all', {}).then(() => null, (error) => `${link.pc.name}: ${asVpcError(error).msg}`))))
    .filter((line) => line !== null);
  if (failed.length) toast(failed.join(' '), 'warn');
  else toast(`Locked: ${names}`);
}
