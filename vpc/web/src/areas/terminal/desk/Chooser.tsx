import { IconX } from '@tabler/icons-react';
import { useState } from 'react';
import { Badge, Button, ErrorState, PcBadge, PcScope, Row, Section, Segmented, usePcs, useSession, useSystem, VpcError } from '../../../core/index.ts';
import { Unread } from '../../overview/Unread.tsx';
import { useAsked } from '../../overview/useAsked.ts';
import { useFolders } from '../list/folders.tsx';
import { NewSheet } from '../list/NewSheet.tsx';
import { shortened } from '../paths/paths.ts';
import type { Place, TermRow } from '../types/term.ts';
import { noun } from '../lib/words.ts';
import css from './desk.module.css';

/** Which terminal stands beside the first one: of this PC, or of the other. `locked`: this PC is, and this half says so too. */
export function Chooser({ pc, not, locked, onChoose, onClose }: { pc: string; not: string | null; locked: boolean; onChoose: (place: Place) => void; onClose: () => void }) {
  const pcs = usePcs();
  const [name, setName] = useState(pc);
  const own = pcs.find((one) => one.name === name)!;
  return (
    <PcScope pc={own} className={css.chooser}>
      <div className={css.choose}>
        {pcs.length > 1 && <Segmented label="PC" value={name} onChange={setName} options={pcs.map((one) => ({ v: one.name, label: one.name }))} />}
        <Button kind="plain" icon={IconX} label="Only one terminal" onClick={onClose} />
      </div>
      {locked && name === pc ? <ErrorState error={new VpcError('locked', '')} />
        : <Choices key={name} not={name === pc ? not : null} onChoose={(id) => onChoose({ pc: name, id })} />}
    </PcScope>
  );
}

function Choices({ not, onChoose }: { not: string | null; onChoose: (id: string) => void }) {
  const words = useSystem();
  const { unlocked, state } = useSession();
  const { data, error, again } = useAsked<{ rows: TermRow[] }>('terms');
  const { folders } = useFolders(unlocked);
  const [making, setMaking] = useState(false);
  if (!data || !unlocked) return <Unread error={error} again={again} />;
  const rows = data.rows.filter(({ id }) => id !== not);
  return (
    <>
      {rows.length > 0 && (
        <Section>
          {rows.map((row) => <Row key={row.id} lead={<PcBadge size={24} />} title={row.title} note={shortened(row.folder, folders?.home)} value={row.root ? <Badge tone="danger">{words.root}</Badge> : undefined} onClick={() => onChoose(row.id)} />)}
        </Section>
      )}
      <Button disabled={state !== 'ready'} onClick={() => setMaking(true)}>New {noun(words)}</Button>
      {making && <NewSheet root={false} onClose={() => setMaking(false)} onDone={onChoose} />}
    </>
  );
}
