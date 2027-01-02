import { go, Row, Section, Segmented, setPref, Sheet, Toggle, useAct, usePc, usePcs, useSession, useSize, useSystem } from '../../../core/index.ts';
import { Places } from '../browse/Places.tsx';
import { Way } from '../browse/Way.tsx';
import { useHere } from '../hooks/useHere.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { editorAt, hasEditor } from '../lib/deep.ts';
import { BOTH, usePane } from '../lib/pane.ts';
import { one, pathTo } from '../lib/refs.ts';
import type { Ask, Look, Ref } from '../types/files.ts';
import css from './actions.module.css';

const SORTS: { v: Look['sort']; label: string }[] = [{ v: 'name', label: 'Name' }, { v: 'size', label: 'Size' }, { v: 'mtime', label: 'Changed' }];

/** Everything about the folder that is on view: the way to it and the places, what can be done with it, and how it is shown. */
export function FolderSheet({ at, root, look, onLook, onAsk, onSizes, onAll, onEnter, onClose }: {
  at: Ref; root: boolean; look: Look; onLook: (patch: Partial<Look>) => void; onAsk: (ask: Ask) => void; onSizes: () => void; onAll: (() => unknown) | null; onEnter: (ref: Ref) => void; onClose: () => void;
}) {
  const pc = usePc();
  const { path, asRoot } = useSystem();
  const { actions, caps } = useSession();
  const act = useAct();
  const { places, home, chat, setChat } = usePlaces();
  const { both = null } = usePane();
  const side = usePcs().length > 2 ? 'Two PCs side by side' : 'Both PCs side by side';
  const phone = useSize() === 'phone';
  const here = useHere(at, true, root, onClose);
  const then = (what: () => unknown) => () => { onClose(); return what(); };
  const name = at.path === home ? 'Home' : path.name(at.path);
  return (
    <Sheet open onClose={onClose} title={name} pc={pc.name} danger={root}>
      <i className={css.whole} hidden />
      {places && (root || at.path !== home) && (
        <div className={css.where}>
          <Way at={at} home={home} onGo={(ref) => { onClose(); onEnter(ref); }} />
          <Places places={places} here={root ? undefined : at.path} onRoot={(ref) => onAsk({ kind: 'root', ref })} />
        </div>
      )}
      <Section>
        {phone && <Row title="Sort" value={SORTS.find(({ v }) => v === look.sort)?.label} onClick={() => onAsk({ kind: 'sort' })} />}
        <Row title="Hidden files" note="Names that begin with a dot" end={<Toggle label="Hidden files" checked={look.hidden} onChange={(hidden) => onLook({ hidden })} />} />
        {onAll && <Row title="Select everything" onClick={then(onAll)} />}
        {!root && hasEditor() && <Row title="Open as a project" onClick={then(() => go(editorAt(pc.name, at, false)))} />}
        {here.open && <Row title={here.word} onClick={here.open} />}
        {here.copy && <Row title="Copy path" onClick={here.copy} />}
        {actions.has(root ? 'rfiles.du' : 'files.du') && <Row title="Folder sizes" onClick={then(onSizes)} />}
        <Row title="Properties" onClick={() => onAsk({ kind: 'stat', items: [{ name, type: 'dir', size: 0, mtime: 0, ref: at }] })} />
        {!root && <Row title="Transfers" onClick={then(() => go([pc.name, 'files', 'transfers']))} />}
        {!root && caps.chat && actions.has('chat.folder') && (
          <Row title="Allow the chat to save here" note="Files that you send to the bot can go into this folder"
            end={<Toggle label="Allow the chat to save here" checked={chat.includes(at.path)} onChange={async (on) => setChat((await act('chat.folder', { ...one('path', at), on }, { vars: { name } })).folders)} />} />
        )}
        {both !== null && <Row title={side} end={<Toggle label={side} checked={both} onChange={(on) => { onClose(); setPref(BOTH, on); }} />} />}
        {root ? <Row title="As yourself again" onClick={then(() => go(pathTo(pc.name, at, false)))} />
          : actions.has('rfiles.list') && <Row title={asRoot} onClick={() => onAsk({ kind: 'root', ref: at })} />}
      </Section>
    </Sheet>
  );
}

/** What the two ways round mean for each column. */
const WAYS: Record<Look['sort'], [up: string, down: string]> = { name: ['A to Z', 'Z to A'], size: ['Smallest first', 'Largest first'], mtime: ['Oldest first', 'Newest first'] };

export function SortSheet({ look, onLook, onClose }: { look: Look; onLook: (patch: Partial<Look>) => void; onClose: () => void }) {
  const [up, down] = WAYS[look.sort];
  return (
    <Sheet open onClose={onClose} title="Sort">
      <Section>
        {SORTS.map(({ v, label }) => <Row key={v} title={label} selected={look.sort === v} onClick={() => { onLook({ sort: v, desc: v !== 'name' }); onClose(); }} />)}
      </Section>
      <Segmented label="Order" value={look.desc ? 'down' : 'up'} options={[{ v: 'up', label: up }, { v: 'down', label: down }]} onChange={(way) => onLook({ desc: way === 'down' })} />
    </Sheet>
  );
}
