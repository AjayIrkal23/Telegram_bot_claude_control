import { asVpcError } from '../net/error.ts';
import { forgetTypedPins } from '../pin/forget.ts';
import { getLinks } from '../state/app.ts';
import { toast } from '../state/overlays.ts';
import { systemOf } from '../system.ts';
import type { Link } from '../types/link.ts';
import { askTap } from './ask.tsx';

/** A Windows PC has PowerShell where the others have a terminal. */
function whatEnds(links: Link[]): string {
  const windows = links.filter((link) => systemOf(link.pc, link.get()).system === 'windows').length;
  const [views, running] = windows === 0 ? ['terminal', 'Terminals'] : windows === links.length ? ['PowerShell', 'PowerShell']
    : ['terminal and PowerShell', 'Terminals, PowerShell'];
  return `Screens and ${views} views end. ${running} and programs go on running.`;
}

/** Lock everything: asked once, done on every PC that is connected (security.md 6). It needs no unlock and no PIN. */
export async function lockEverything(): Promise<void> {
  const links = getLinks().filter((link) => link.get().state === 'ready' || link.get().state === 'locked');
  if (!links.length) {
    toast('No PC is connected. In the chat, /lock does the same.', 'warn');
    return;
  }
  const names = links.map((link) => link.pc.name).join(' and ');
  if (!await askTap(null, { title: `Lock everything on ${names}?`, does: 'Lock everything', text: whatEnds(links) })) return;
  forgetTypedPins();
  const ends = await Promise.all(links.map((link) => link.root('vpc.lock_all', {}).then(() => ({ name: link.pc.name, why: null }), (error) => ({ name: link.pc.name, why: asVpcError(error).msg }))));
  const locked = ends.filter(({ why }) => why === null).map(({ name }) => name).join(' and ');
  // One that stayed open comes first; its own words often begin with its name.
  const open = ends.flatMap(({ name, why }) => (why === null ? [] : [`${name} was not locked. ${why.startsWith(`${name} `) ? `It${why.slice(name.length)}` : why}`]));
  toast([...open, ...(locked ? [`Locked: ${locked}`] : [])].join(' '), open.length ? 'warn' : 'info');
}
