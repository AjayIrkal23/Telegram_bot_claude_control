/** The sheet that asks for a new name and password (ui-shell 4.4), with what is wrong while he types. */
import { useId, useState, type FormEvent } from 'react';
import { Button } from '../kit/Button.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { nameWrong, passwordWrong } from '../lib/password.ts';
import { present } from '../state/overlays.ts';
import type { Pc } from '../types/pc.ts';
import css from './login.module.css';

export type Named = { user: string; password: string };

export function askPassword(pc: Pc, user = ''): Promise<Named | null> {
  return present<Named | null>((done) => <SetPassword pc={pc} user={user} done={done} />);
}

function SetPassword({ pc, user, done }: { pc: Pc; user: string; done: (named: Named | null) => void }) {
  const id = useId();
  const [open, setOpen] = useState(true);
  const [name, setName] = useState(user);
  const [password, setPassword] = useState('');
  const [again, setAgain] = useState('');
  const [shown, setShown] = useState(false);
  const close = (named: Named | null) => { setOpen(false); done(named); };
  const wrong = (name && nameWrong(name)) || (password && passwordWrong(password, name))
    || (again && again !== password ? 'The two are not the same.' : null);
  const whole = !nameWrong(name) && !passwordWrong(password, name) && again === password;
  const send = (event: FormEvent) => {
    event.preventDefault();
    if (whole) close({ user: name.toLowerCase(), password });
  };
  const type = shown ? 'text' : 'password';
  return (
    // "Set" stands below what scrolls, and "Show" beside the password as on the page Sign in: both stay on view over the keyboard of a small phone.
    <Sheet open={open} onClose={() => close(null)} title="Name and password" pc={pc.name}
      actions={<Button submit form={id} kind="primary" disabled={!whole}>Set</Button>}>
      <form id={id} className={css.list} onSubmit={send}>
        {pc.shared && <p className={css.note}>Other people use this PC with your login and could read this password. Take one that you use nowhere else.</p>}
        <label className={css.field}>Name
          <input value={name} name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} onChange={(event) => setName(event.target.value)} />
        </label>
        <label className={css.field}>New password
          <span className={css.secret}>
            <input type={type} value={password} name="new-password" autoComplete="new-password" onChange={(event) => setPassword(event.target.value)} />
            <Button kind="plain" onClick={() => setShown(!shown)}>{shown ? 'Hide' : 'Show'}</Button>
          </span>
        </label>
        <div className={css.strength} aria-hidden="true"><i style={{ width: `${Math.min(100, [...password].length * 5)}%` }} /></div>
        <label className={css.field}>The same again
          <input type={type} value={again} autoComplete="new-password" onChange={(event) => setAgain(event.target.value)} />
        </label>
        {wrong && <p className={css.reason} role="alert">{wrong}</p>}
      </form>
    </Sheet>
  );
}
