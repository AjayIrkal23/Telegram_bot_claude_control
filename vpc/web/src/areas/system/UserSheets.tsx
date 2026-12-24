import { useState, type FormEvent } from 'react';
import { Button, Row, Sheet, Toggle, useAct, usePc } from '../../core/index.ts';
import css from './system.module.css';
import type { UserRow } from './types.ts';

const NAME = /^[a-z_][a-z0-9_-]{0,31}$/;

type Done = { onClose: () => void; onDone: () => void };

/** A new account. The password goes only into the sealed part of the action. */
export function AddUserSheet({ onClose, onDone }: Done) {
  const pc = usePc();
  const act = useAct();
  const [name, setName] = useState('');
  const [full, setFull] = useState('');
  const [password, setPassword] = useState('');
  const [admin, setAdmin] = useState(false);
  const ready = NAME.test(name) && password.length > 0;
  const add = async () => {
    if (!ready) return;
    await act('user.add', { name, admin, ...(full.trim() ? { full: full.trim() } : {}) },
      { secret: { password }, vars: { name, note: admin ? ' It can change everything on this PC.' : '' } });
    onDone();
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title="Add a user" pc={pc.name}
      actions={<Button kind="primary" wide disabled={!ready} onClick={add}>Add user</Button>}>
      <Row title="Administrator" end={<Toggle label="Administrator" checked={admin} onChange={setAdmin} />} />
      <form className={css.form} onSubmit={(event: FormEvent) => { event.preventDefault(); void add().catch(() => {}); }}>
        <label>Short name<input value={name} onChange={(e) => setName(e.target.value.toLowerCase())} autoCapitalize="off" autoCorrect="off" spellCheck={false} maxLength={32} /></label>
        <label>Full name<input value={full} onChange={(e) => setFull(e.target.value)} maxLength={64} /></label>
        <label>Password<input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} maxLength={200} /></label>
      </form>
    </Sheet>
  );
}

/** What can be done with one account. The desktop user's own stays: this app and Claude use it. */
export function UserSheet({ user, onClose, onDone }: Done & { user: UserRow }) {
  const pc = usePc();
  const act = useAct();
  const [password, setPassword] = useState('');
  const vars = { name: user.name };
  const remove = async (remove_files: boolean) => {
    await act('user.delete', { name: user.name, remove_files }, { vars: { ...vars, remove_files: remove_files ? 'on' : 'off' } });
    onDone();
    onClose();
  };
  const change = async (event: FormEvent) => {
    event.preventDefault();
    if (!password) return;
    await act('user.password', { name: user.name }, { secret: { password }, vars });
    setPassword('');
  };
  return (
    <Sheet open onClose={onClose} title={user.name} pc={pc.name}>
      {user.me ? <p className={css.why}>This is the desktop user: it is not changed or removed from here, and Claude uses its stored password.</p> : (
        <>
          <Row title="Administrator" end={<Toggle label="Administrator" checked={user.admin}
            onChange={async (on) => { await act('user.admin', { name: user.name, on }, { vars }); onDone(); }} />} />
          <form className={css.form} onSubmit={(event) => { void change(event).catch(() => {}); }}>
            <label>New password<input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} maxLength={200} /></label>
            <Button submit disabled={!password}>Set password</Button>
          </form>
          <div className={css.buttons}>
            <Button kind="danger" onClick={() => remove(false)}>Delete, keep files</Button>
            <Button kind="danger" onClick={() => remove(true)}>Delete with files</Button>
          </div>
        </>
      )}
    </Sheet>
  );
}
