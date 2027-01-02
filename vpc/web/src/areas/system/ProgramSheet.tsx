import { useRef, useState } from 'react';
import { Button, Segmented, Sheet, TextRow, useAct, usePc, VpcError } from '../../core/index.ts';
import { changeCount, SimulationLists } from './SimulationLists.tsx';
import css from './system.module.css';
import type { Simulation } from './types.ts';
import { WORDS } from './words.ts';

// The rule of vpc-root (root/verbs/packages.py), asked here so that he does not learn it after holding the button and typing the PIN.
const SNAP = /^(?=.*[a-z])[a-z0-9]+(?:-[a-z0-9]+)*(?:_[a-z0-9]{1,10})?$/;

/** Install or remove one program by its name. For apt the dry run comes first; its removals stand above the button. */
export function ProgramSheet({ op, onClose }: { op: 'install' | 'remove'; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const [kind, setKind] = useState<'apt' | 'snap'>('apt');
  const [names, setNames] = useState<string[]>([]);
  const [checked, setChecked] = useState('');          // what the dry run was asked for stays in the field
  const [found, setFound] = useState<Simulation | null>(null);
  const [failed, setFailed] = useState('');
  const [typed, setTyped] = useState('');
  const turn = useRef(0);          // a dry run takes seconds: its answer counts only for the name that still stands in the field
  const word = op === 'install' ? 'Install' : 'Remove';
  // A snap has no dry run, so its first button already takes it away: the red one, with the name, as for apt.
  const taking = kind === 'snap' && op === 'remove';
  const snap = typed.trim().toLowerCase();
  const named = SNAP.test(snap) && snap.length <= 60 ? ` ${snap}` : '';

  const forget = () => { turn.current += 1; setFound(null); setFailed(''); setChecked(''); };
  const refuse = (msg: string) => { setFailed(msg); throw new VpcError('bad_args', msg); };
  // A check that did not come through throws on: the field then keeps what he typed, with its button.
  const check = async (text: string) => {
    const wanted = [...new Set(text.toLowerCase().split(/[\s,]+/).filter(Boolean))];
    forget();
    if (!wanted.length) return;
    if (kind === 'snap') {
      if (wanted.length > 1) refuse('One snap at a time.');
      if (!SNAP.test(wanted[0]) || wanted[0].length > 60) refuse('That is no name of a snap.');
      await act(`pkg.snap.${op}`, { name: wanted[0] }, { vars: { name: wanted[0] } });
      onClose();
      return;
    }
    const mine = turn.current;
    try {
      const answer: Simulation = await act('pkg.simulate', { op, names: wanted }, { quiet: true });
      if (mine !== turn.current) throw new VpcError('cancelled', '');
      setNames(wanted);
      setFound(answer);
      setChecked(text);
    } catch (error) {
      if (mine === turn.current) setFailed((error as VpcError).msg);
      throw error;
    }
  };
  const change = async () => {
    await act(`pkg.apt.${op}`, { names }, { vars: { list: names.join(', ') } });
    onClose();
  };
  const what = names.length === 1 ? names[0] : `${names.length} programs`;
  const [they, are] = names.length === 1 ? ['it', 'is'] : ['they', 'are'];
  const remove = found && !found.refused && changeCount(found) > 0 ? <Button kind="danger" wide onClick={change}>{word} {what}</Button>
    : taking && snap ? <Button kind="danger" wide onClick={() => check(typed)}>Remove{named}</Button> : undefined;
  return (
    <Sheet open onClose={onClose} title={`${word} a program`} pc={pc.name} actions={remove}>
      <div className={css.filters}>
        <Segmented label="From where" value={kind} options={WORDS.kinds} onChange={(next) => { setKind(next); forget(); }} />
      </div>
      {/* another name in the field: what was found for the last one goes, and its button with it */}
      <div onChange={(event) => { forget(); setTyped((event.target as HTMLInputElement).value); }}
        onSubmit={() => { if (taking && snap) check(typed).catch(() => {}); }}>
        {/* The field's own button shows while value and text differ: none where the red one stands. */}
        <TextRow label="Name of the program" value={taking ? typed : checked} mono placeholder="htop" maxLength={200} save={kind === 'snap' ? word : 'Check'} onSave={check} />
      </div>
      {failed && <p className={css.why} role="alert">{failed}</p>}
      {found?.refused && <p className={css.why}>{found.refused}</p>}
      {found && <SimulationLists found={found} />}
      {found && !found.refused && changeCount(found) === 0 && (
        <p className={css.why}>Nothing would change: {they} {are} {op === 'install' ? 'installed already.' : 'not installed.'}</p>
      )}
    </Sheet>
  );
}
