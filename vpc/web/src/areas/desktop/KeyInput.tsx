import { useState } from 'react';
import { Button, usePc, useSystem } from '../../core/index.ts';
import { accelerator, needsMore, NONE, type Modifiers } from './keys.ts';
import css from './desktop.module.css';

type Props = {
  onAdd: (binding: string) => void;
  /** What stands in the fields and is not added yet: whoever saves takes it along. */
  onDraft: (binding: string | null) => void;
};

/** A phone cannot capture a key combination of the PC: he taps the modifiers and types the name of the key. */
export function KeyInput({ onAdd, onDraft }: Props) {
  const pc = usePc();
  const { superKey } = useSystem();
  const [held, setHeld] = useState<Modifiers>(NONE);
  const [key, setKey] = useState('');
  const binding = accelerator(held, key);
  const names: [keyof Modifiers, string][] = [['superKey', superKey], ['ctrl', 'Ctrl'], ['alt', 'Alt'], ['shift', 'Shift']];
  const put = (modifiers: Modifiers, typed: string) => { setHeld(modifiers); setKey(typed); onDraft(accelerator(modifiers, typed)); };
  return (
    <form className={css.keys} onSubmit={(event) => { event.preventDefault(); if (binding) { onAdd(binding); put(NONE, ''); } }}>
      <div className={css.buttons}>
        {names.map(([name, word]) => (
          <Button key={name} pressed={held[name]} kind={held[name] ? 'primary' : 'soft'} onClick={() => put({ ...held, [name]: !held[name] }, key)}>{word}</Button>
        ))}
      </div>
      <div className={css.field}>
        <input value={key} onChange={(event) => put(held, event.target.value)} aria-label="Key" placeholder="q, F4, Page_Up" autoComplete="off"
          autoCapitalize="off" spellCheck={false} />
        <Button submit disabled={!binding}>Add keys</Button>
      </div>
      {needsMore(held, key) && (
        <p className={css.note} role="status">{`Hold ${superKey}, Ctrl or Alt with it: alone, this key could not be typed at ${pc.name} any more.`}</p>
      )}
    </form>
  );
}
