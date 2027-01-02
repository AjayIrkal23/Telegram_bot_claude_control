import { useId, useState, type FormEvent, type InputHTMLAttributes } from 'react';
import { Button, Row, Sheet, Toggle, useAct, usePc, useSession, type VpcError } from '../../core/index.ts';
import { Keys } from './Keys.tsx';
import css from './system.module.css';
import type { UserRow } from './types.ts';
import own from './users.module.css';

// The rules of vpc-root (root/verbs/users.py), asked here so that he does not learn them after holding the button and typing the PIN.
const NAME = /^[a-z][a-z0-9_-]{0,31}$/;
const UNPRINTABLE = /(?! )[\p{C}\p{Z}]/u;
const takes = (password: string) => [...password].length >= 8 && password.length <= 200 && !UNPRINTABLE.test(password);
const PASSWORD = '8 characters or more, without tabs or line breaks.';

/** `onDone`: the accounts may be others now, read them again. */
type Done = { onClose: () => void; onDone: () => void };

/** Also a change that failed may have gone half of the way (a new user without a password, files still being deleted); one that he called off has not begun. */
async function then(done: () => void, work: Promise<unknown>): Promise<void> {
  try {
    await work;
  } catch (error) {
    if ((error as VpcError).code !== 'cancelled') done();
    throw error;
  }
  done();
}

/** A field of an account, with what it takes written under it while `wrong`. */
function Field({ label, wrong, ...input }: { label: string; wrong?: string } & InputHTMLAttributes<HTMLInputElement>) {
  const note = useId();
  return (
    <div className={own.form}>
      <label>{label}<input {...input} aria-invalid={wrong ? true : undefined} aria-describedby={wrong ? note : undefined} /></label>
      {wrong && <p id={note} className={own.hint}>{wrong}</p>}
    </div>
  );
}

/** A new account. The password goes only into the sealed part of the action. */
export function AddUserSheet({ taken, onClose, onDone }: Done & { taken: string[] }) {
  const pc = usePc();
  const act = useAct();
  const [name, setName] = useState('');
  const [full, setFull] = useState('');
  const [password, setPassword] = useState('');
  const [admin, setAdmin] = useState(false);
  const [saving, setSaving] = useState(false);
  const wrongName = taken.includes(name) ? `${pc.name} has a user ${name} already.`
    : name && !NAME.test(name) ? 'Small letters, digits, - and _, beginning with a letter.' : undefined;
  const person = full.trim().replace(/\s+/g, ' ');          // a copied name often holds a space that vpc-root does not take
  const wrongFull = /[:,]/.test(person) ? 'Without : and ,' : UNPRINTABLE.test(person) ? 'It holds an invisible character: type it by hand.' : undefined;
  const ready = Boolean(name) && !wrongName && !wrongFull && takes(password);
  const add = async () => {
    if (!ready || saving) return;
    setSaving(true);
    try {
      await then(onDone, act('user.add', { name, admin, ...(person ? { full: person } : {}) },
        { secret: { password }, vars: { name, note: admin ? ' It can change everything on this PC.' : '' } }));
      onClose();
    } finally {
      setSaving(false);
    }
  };
  return (
    <Sheet open onClose={onClose} title="Add a user" pc={pc.name}
      actions={<Button kind="primary" wide busy={saving} disabled={!ready} onClick={add}>Add user</Button>}>
      <form onSubmit={(event: FormEvent) => { event.preventDefault(); void add().catch(() => {}); }}>
        <Field label="Short name" wrong={wrongName} value={name} onChange={(e) => setName(e.target.value.toLowerCase())} autoCapitalize="off" autoCorrect="off" spellCheck={false} maxLength={32} />
        <Field label="Full name" wrong={wrongFull} value={full} onChange={(e) => setFull(e.target.value)} maxLength={64} />
        <Field label="Password" wrong={password && !takes(password) ? PASSWORD : undefined} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} maxLength={200} />
        {/* with several fields, Enter sends a form only when it has a button of its own */}
        <button type="submit" hidden />
      </form>
      <Row title="Administrator" end={<Toggle label="Administrator" checked={admin} onChange={setAdmin} />} />
    </Sheet>
  );
}

/** What can be done with one account. The desktop user's own stays: this app and Claude use it. */
export function UserSheet({ user, onClose, onDone }: Done & { user: UserRow }) {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  const [password, setPassword] = useState('');
  const [saving, setSaving] = useState(false);
  const vars = { name: user.name };
  const remove = async (remove_files: boolean) => {
    // The two differ in what cannot be undone, so the title and the held button say it, not a sentence below.
    const before = remove_files ? 'Delete the user {name} and all their files from {pc}?' : 'Delete the user {name} from {pc}? Their files stay.';
    await then(onDone, act('user.delete', { name: user.name, remove_files }, { vars, before }));
    onClose();
  };
  const change = async (event: FormEvent) => {
    event.preventDefault();
    if (!takes(password) || saving) return;
    setSaving(true);
    try {
      await act('user.password', { name: user.name }, { secret: { password }, vars });
      setPassword('');
    } finally {
      setSaving(false);
    }
  };
  return (
    <Sheet open onClose={onClose} title={user.name} pc={pc.name}>
      {user.me ? <p className={css.why}>This is the desktop user: it is not changed or removed from here, and Claude uses its stored password.</p> : (
        <Keys className="">
          {actions.has('user.admin') && (
            <Row title="Administrator" end={<Toggle label="Administrator" checked={user.admin}
              onChange={(on) => then(onDone, act('user.admin', { name: user.name, on }, { vars }))} />} />
          )}
          {actions.has('user.password') && (
            <form onSubmit={(event) => { void change(event).catch(() => {}); }}>
              <Field label="New password" wrong={password && !takes(password) ? PASSWORD : undefined} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} maxLength={200} />
              <Button submit wide busy={saving} disabled={!takes(password)}>Set password</Button>
            </form>
          )}
          {actions.has('user.delete') && (
            <div className={own.ends}>
              <Button kind="danger" onClick={() => remove(false)}>Delete, keep files</Button>
              <Button kind="danger" onClick={() => remove(true)}>Delete with files</Button>
            </div>
          )}
        </Keys>
      )}
    </Sheet>
  );
}
