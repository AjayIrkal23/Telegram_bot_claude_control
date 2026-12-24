import { IconArrowDown, IconArrowUp, IconChartPie, IconFolderCode, IconInfoCircle, IconListCheck, IconUser, IconShieldHalf } from '@tabler/icons-react';
import { Button, go, Row, Section, Sheet, Toggle, usePc, useSession, useSystem } from '../../../core/index.ts';
import { editorAt, hasEditor } from '../lib/deep.ts';
import { pathTo } from '../lib/refs.ts';
import type { Ask, Look, Ref } from '../types/files.ts';

const SORTS: { v: Look['sort']; label: string }[] = [{ v: 'name', label: 'Name' }, { v: 'size', label: 'Size' }, { v: 'mtime', label: 'Changed' }];

/** What can be done with the folder that is on view, and how it is shown. */
export function FolderSheet({ at, root, look, onLook, onAsk, onSizes, onAll, onClose }: {
  at: Ref; root: boolean; look: Look; onLook: (patch: Partial<Look>) => void; onAsk: (ask: Ask) => void; onSizes: () => void; onAll: () => unknown; onClose: () => void;
}) {
  const pc = usePc();
  const { path, asRoot } = useSystem();
  const { actions } = useSession();
  const then = (what: () => unknown) => () => { onClose(); return what(); };
  const name = path.name(at.path);
  return (
    <Sheet open onClose={onClose} title={name} pc={pc.name} danger={root}>
      <Section>
        <Row title="Hidden files" note="Names that begin with a dot" end={<Toggle label="Hidden files" checked={look.hidden} onChange={(hidden) => onLook({ hidden })} />} />
        <Row icon={IconListCheck} title="Mark everything" onClick={then(onAll)} />
        {!root && hasEditor() && <Row icon={IconFolderCode} title="Open as a project" onClick={then(() => go(editorAt(pc.name, at, false)))} />}
        {actions.has(root ? 'rfiles.du' : 'files.du') && <Row icon={IconChartPie} title="Folder sizes" onClick={then(onSizes)} />}
        <Row icon={IconInfoCircle} title="Properties" onClick={() => onAsk({ kind: 'stat', items: [{ name, type: 'dir', size: 0, mtime: 0, ref: at }] })} />
        {root ? <Row icon={IconUser} title="As yourself again" onClick={then(() => go(pathTo(pc.name, at, false)))} />
          : actions.has('rfiles.list') && <Row icon={IconShieldHalf} title={asRoot} onClick={() => onAsk({ kind: 'root', ref: at })} />}
      </Section>
    </Sheet>
  );
}

export function SortSheet({ look, onLook, onClose }: { look: Look; onLook: (patch: Partial<Look>) => void; onClose: () => void }) {
  return (
    <Sheet open onClose={onClose} title="Sort" actions={(
      <Button icon={look.desc ? IconArrowDown : IconArrowUp} onClick={() => onLook({ desc: !look.desc })}>{look.desc ? 'Down' : 'Up'}</Button>
    )}>
      <Section>
        {SORTS.map(({ v, label }) => <Row key={v} title={label} selected={look.sort === v} onClick={() => { onLook({ sort: v, desc: v !== 'name' }); onClose(); }} />)}
      </Section>
    </Sheet>
  );
}
