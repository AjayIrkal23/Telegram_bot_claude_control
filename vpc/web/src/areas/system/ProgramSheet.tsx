import { useState } from 'react';
import { Button, Segmented, Sheet, TextRow, useAct, usePc, type VpcError } from '../../core/index.ts';
import { SimulationLists } from './SimulationLists.tsx';
import css from './system.module.css';
import type { Simulation } from './types.ts';
import { WORDS } from './words.ts';

/** Install or remove one program by its name. For apt the dry run comes first; its removals stand above the button. */
export function ProgramSheet({ op, onClose }: { op: 'install' | 'remove'; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const [kind, setKind] = useState<'apt' | 'snap'>('apt');
  const [names, setNames] = useState<string[]>([]);
  const [found, setFound] = useState<Simulation | null>(null);
  const [failed, setFailed] = useState('');
  const word = op === 'install' ? 'Install' : 'Remove';

  const check = async (text: string) => {
    const wanted = text.split(/[\s,]+/).filter(Boolean);
    setFound(null);
    setFailed('');
    if (!wanted.length) return;
    if (kind === 'snap') {
      await act(`pkg.snap.${op}`, { name: wanted[0] }, { vars: { name: wanted[0] } });
      onClose();
      return;
    }
    setNames(wanted);
    try {
      setFound(await act('pkg.simulate', { op, names: wanted }, { quiet: true }));
    } catch (error) {
      setFailed((error as VpcError).msg);
    }
  };
  const change = async () => {
    await act(`pkg.apt.${op}`, { names }, { vars: { list: names.join(', ') } });
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title={`${word} a program`} pc={pc.name}
      actions={found && !found.refused ? <Button kind="danger" wide onClick={change}>{word} {names.join(', ')}</Button> : undefined}>
      <div className={css.filters}>
        <Segmented label="From where" value={kind} options={WORDS.kinds} onChange={(next) => { setKind(next); setFound(null); setFailed(''); }} />
      </div>
      <TextRow label="Name of the program" value="" mono placeholder="htop" maxLength={200} save={kind === 'snap' ? word : 'Check'} onSave={check} />
      {failed && <p className={css.why}>{failed}</p>}
      {found?.refused && <p className={css.why}>{found.refused}</p>}
      {found && <SimulationLists found={found} />}
    </Sheet>
  );
}
