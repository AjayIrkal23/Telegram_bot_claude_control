import { IconUserPlus } from '@tabler/icons-react';
import { useState } from 'react';
import { Badge, Button, ErrorState, Loading, Row, Screen, Section, SettingRows, useTopic } from '../../core/index.ts';
import css from './system.module.css';
import type { UserRow } from './types.ts';
import { AddUserSheet, UserSheet } from './UserSheets.tsx';

/** Accounts: add, delete, administrator, new password; the automatic login stands below. */
export function UsersPage() {
  const [turn, setTurn] = useState(0);
  const [adding, setAdding] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);
  const { data, error } = useTopic<{ rows: UserRow[] }>('users', { turn });
  const found = data?.rows.find((row) => row.name === picked);
  const changed = () => setTurn((n) => n + 1);
  return (
    <Screen title="Users" actions={<Button icon={IconUserPlus} onClick={() => setAdding(true)}>Add</Button>}>
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {data && (
        <Section>
          {data.rows.map((user) => (
            <Row key={user.name} title={user.name} note={[user.full, user.admin ? 'administrator' : ''].filter(Boolean).join(', ') || undefined}
              value={user.me ? <Badge>desktop user</Badge> : undefined} onClick={() => setPicked(user.name)} />
          ))}
        </Section>
      )}
      <div className={css.block}><SettingRows panel="users" /></div>
      {adding && <AddUserSheet onClose={() => setAdding(false)} onDone={changed} />}
      {found && <UserSheet user={found} onClose={() => setPicked(null)} onDone={changed} />}
    </Screen>
  );
}
