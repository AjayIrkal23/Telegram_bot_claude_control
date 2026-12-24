import { IconPlus, IconX } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, ErrorState, Loading, PcBadge, Row, Section, Segmented, usePcs, useSystem, useTopic } from '../../../core/index.ts';
import { PcScope } from '../../../core/kit/PcBadge.tsx';
import { NewSheet } from '../list/NewSheet.tsx';
import type { Place, TermRow } from '../types/term.ts';
import { noun } from '../lib/words.ts';
import css from './desk.module.css';

/** Which terminal stands beside the first one: of this PC, or of the other. */
export function Chooser({ pc, not, onChoose, onClose }: { pc: string; not: string | null; onChoose: (place: Place) => void; onClose: () => void }) {
  const pcs = usePcs();
  const [name, setName] = useState(pc);
  const own = pcs.find((one) => one.name === name)!;
  return (
    <PcScope pc={own} className={css.chooser}>
      <div className={css.choose}>
        {pcs.length > 1 && <Segmented label="PC" value={name} onChange={setName} options={pcs.map((one) => ({ v: one.name, label: one.name }))} />}
        <Button kind="plain" icon={IconX} label="Only one terminal" onClick={onClose} />
      </div>
      <Choices key={name} not={name === pc ? not : null} onChoose={(id) => onChoose({ pc: name, id })} />
    </PcScope>
  );
}

function Choices({ not, onChoose }: { not: string | null; onChoose: (id: string) => void }) {
  const words = useSystem();
  const { data, error } = useTopic<{ rows: TermRow[] }>('terms');
  const [making, setMaking] = useState(false);
  if (!data) return error ? <ErrorState error={error} /> : <Loading />;
  const rows = data.rows.filter(({ id }) => id !== not);
  return (
    <>
      {rows.length > 0 && (
        <Section>
          {rows.map((row) => <Row key={row.id} lead={<PcBadge size={24} />} title={row.title} note={row.folder} value={row.root ? words.root : undefined} onClick={() => onChoose(row.id)} />)}
        </Section>
      )}
      <Button icon={IconPlus} onClick={() => setMaking(true)}>New {noun(words)}</Button>
      {making && <NewSheet root={false} onClose={() => setMaking(false)} onDone={onChoose} />}
    </>
  );
}
