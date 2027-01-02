/** What "Your PCs" reads (contracts 27.6, ui-shell 7.1), and the small words that its parts share. */
import { formatWhen } from '../../lib/format.ts';
import { rank } from '../../shell/newBuild.ts';
import { getLinks } from '../../state/app.ts';
import { useTopic } from '../../state/hooks.ts';
import { keep } from '../../state/keep.ts';
import { INVITE_S, INVITED } from '../../state/pcs.ts';
import type { Link } from '../../types/link.ts';
import type { PcsTopic, PeerRow } from '../../types/pcs.ts';

export const usePcsTopic = () => useTopic<PcsTopic>('pcs');

export const linkOf = (host: string): Link | undefined => getLinks().find((link) => link.pc.host === host);
export const connected = (link: Link | undefined): link is Link => Boolean(link) && ['ready', 'locked'].includes(link!.get().state);

export function reach(row: PeerRow): string {
  if (row.away) return 'not installed at the moment';
  if (row.online) return '● connected';
  return row.heard ? `○ not reached since ${formatWhen(row.heard)}` : '○ not reached yet';
}

export const older = (theirs: string | undefined, mine: string): boolean => Boolean(theirs) && rank(theirs) < rank(mine);

export const listed = (names: string[]): string => new Intl.ListFormat('en-GB').format(names);

/** The PC that joined with the invitation of this device: it came to the list after that was made. */
export function joinedHere({ peers }: PcsTopic): PeerRow | undefined {
  const made = Number(keep.getItem(INVITED) || 0) - INVITE_S;
  return made > 0 ? peers.find(({ since }) => (since ?? 0) >= made) : undefined;
}

/** What stands beside the token before it goes to a PC that others use (contracts 28.4). */
export const tokenThere = (name: string): string =>
  `Whoever uses ${name} with your login can read the token, and with it your chat and every file in it. A bot of its own for ${name} is safer: BotFather, /newbot, takes a minute.`;

/** The PCs that stand on the bot and have no app: no peers, only a name (26.7). */
export const botAlone = ({ me, peers, bot }: PcsTopic): string[] => {
  const known = new Set([me.name, ...peers.map(({ name }) => name), ...peers.flatMap(({ others }) => others)]);
  return bot.names.filter((name) => !known.has(name));
};

/** `dpkg -i` needs root anyway; apt reads a file only with a path in front of it (28.1). */
export const installCommand = (path: string): string => `sudo apt install ./${path.slice(path.lastIndexOf('/') + 1)}`;
