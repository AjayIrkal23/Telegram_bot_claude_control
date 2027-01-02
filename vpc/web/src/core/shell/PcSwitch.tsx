import { IconDevices } from '@tabler/icons-react';
import { useState } from 'react';
import { Button } from '../kit/Button.tsx';
import { PcBadge } from '../kit/PcBadge.tsx';
import { Row } from '../kit/Rows.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import type { Pc } from '../types/pc.ts';

/** One mark that opens the list of the other PCs: more of them than stand beside each other (ui-shell 7.2). */
export function PcSwitch({ others, onPick }: { others: Pc[]; onPick: (name: string) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button kind="plain" icon={IconDevices} label="Switch to another PC" onClick={() => setOpen(true)} />
      <Sheet open={open} onClose={() => setOpen(false)} title="Switch to another PC">
        {others.map((other) => <Row key={other.name} lead={<PcBadge pc={other} size={24} />} title={other.name} onClick={() => { setOpen(false); onPick(other.name); }} />)}
      </Sheet>
    </>
  );
}
