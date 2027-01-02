import { useAct, usePc, usePcs, useSession } from '../../../../core/index.ts';
import { fetchFiles } from '../../download.ts';
import { usePane } from '../../lib/pane.ts';
import { many } from '../../lib/refs.ts';
import type { Ask, Item } from '../../types/files.ts';
import { findLink } from '../lib/core.ts';
import { files } from '../lib/words.ts';
import { copyTo } from '../queue/copy.ts';
import { canShareThese } from '../ShareOut.tsx';

/** `list(path,50)` in the registry: one go into the chat. */
const CHAT = 50;

/** The ways out of this PC for what he has marked: this device, another app, the chat, the other PC. What does not go is `null`, and has no button. */
export function useOut(items: Item[], root: boolean, onAsk: (ask: Ask) => void) {
  const pc = usePc();
  const act = useAct();
  const { actions, caps } = useSession();
  const { peer } = usePane();
  const others = usePcs().filter(({ name }) => name !== pc.name && findLink(name));
  const refs = items.map(({ ref }) => ref);
  const has = actions.has(root ? 'rfiles.download' : 'files.download');
  const plain = items.every(({ type }) => type === 'file');
  return {
    download: has ? () => (items.length === 1 ? fetchFiles(refs, { pc: pc.name, root, act }) : onAsk({ kind: 'download', items })) : null,
    share: has && canShareThese(items) ? () => onAsk({ kind: 'share', items }) : null,
    chat: !root && plain && items.length <= CHAT && actions.has('files.to_chat') && caps.chat ? () => act('files.to_chat', many(refs), { vars: { n: files(items.length) } }) : null,
    // As root there is no such way: the other PC would get what only root may read here.
    over: root || !has ? [] : others.map(({ name }) => ({
      // An empty path: the other half has no folder on view, so he is asked for one and nothing goes into the one before it.
      pc: name, go: () => { if (peer?.pc === name && peer.dir.path) copyTo(items, pc.name, name, peer.dir); else onAsk({ kind: 'over', items, to: name }); },
    })),
  };
}
