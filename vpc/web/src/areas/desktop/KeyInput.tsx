import { useState } from 'react';
import { Button, useSystem } from '../../core/index.ts';
import { accelerator, NONE, type Modifiers } from './keys.ts';
import css from './desktop.module.css';

/** A phone cannot capture a key combination of the PC: he taps the modifiers and types the name of the key. */
export function KeyInput({ onAdd }: { onAdd: (binding: string) => void }) {
  const { superKey } = useSystem();
  const [held, setHeld] = useState<Modifiers>(NONE);
  const [key, setKey] = useState('');
  const binding = accelerator(held, key);
  const names: [keyof Modifiers, string][] = [['superKey', superKey], ['ctrl', 'Ctrl'], ['alt', 'Alt'], ['shift', 'Shift']];
  return (
    <form className={css.keys} onSubmit={(event) => { event.preventDefault(); if (binding) { onAdd(binding); setKey(''); setHeld(NONE); } }}>
      <div className={css.buttons}>
        {names.map(([name, word]) => (
          <Button key={name} pressed={held[name]} kind={held[name] ? 'primary' : 'soft'} onClick={() => setHeld({ ...held, [name]: !held[name] })}>{word}</Button>
        ))}
      </div>
      <div className={css.field}>
        <input value={key} onChange={(event) => setKey(event.target.value)} aria-label="Key" placeholder="q, F4, Page_Up" autoComplete="off"
          autoCapitalize="off" spellCheck={false} />
        <Button submit disabled={!binding}>Add keys</Button>
      </div>
    </form>
  );
}
