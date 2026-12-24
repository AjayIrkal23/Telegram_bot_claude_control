import { IconFileZip, IconFiles } from '@tabler/icons-react';
import { formatBytes, inTelegram, Row, Section, Sheet, useAct, usePc } from '../../../core/index.ts';
import { fetchEach, fetchFiles } from '../download.ts';
import { brief, countOf } from '../lib/refs.ts';
import type { Item } from '../types/files.ts';
import { remember } from './lib/recent.ts';
import { PickFolder } from './PickFolder.tsx';
import { copyTo } from './queue/copy.ts';

type OutProps = { items: Item[]; onClose: () => void };

/** Several at once: one zip, or each for itself, which a phone keeps apart and which goes on when the line breaks. */
export function DownloadSheet({ items, root, onClose }: OutProps & { root: boolean }) {
  const pc = usePc();
  const act = useAct();
  const from = { pc: pc.name, root, act };
  const refs = items.map(({ ref }) => ref);
  const folders = items.filter(({ type }) => type === 'dir').length;
  const size = items.reduce((sum, item) => sum + (item.type === 'file' ? item.size : 0), 0);
  return (
    <Sheet open onClose={onClose} title={`Download ${items.length} items`} pc={pc.name}>
      <Section note={[size ? `${formatBytes(size)}${folders ? ' and what lies in the folders' : ''}.` : '', inTelegram ? 'Telegram asks for each file.' : ''].join(' ').trim()}>
        <Row icon={IconFiles} title="One after the other" note={folders ? 'Files as they are, each folder as a zip. A file goes on when the line breaks.' : 'Each as it is. One that breaks off goes on where it was.'}
          onClick={() => { onClose(); void fetchEach(refs, from).catch(() => {}); }} />
        <Row icon={IconFileZip} title="One zip" note="A zip that breaks off begins anew." onClick={async () => { await fetchFiles(refs, from); onClose(); }} />
      </Section>
    </Sheet>
  );
}

/** Files and folders to the other PC: he chooses the folder there, and the two PCs do the rest. */
export function OverSheet({ items, to, onClose }: OutProps & { to: string }) {
  const { name } = usePc();
  return (
    <PickFolder pc={to} title={`Copy ${brief(countOf(items))}`} word="Copy" onClose={onClose} onPick={(dir) => { remember(to, dir); copyTo(items, name, to, dir); onClose(); }} />
  );
}
