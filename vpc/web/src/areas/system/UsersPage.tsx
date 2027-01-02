import { IconUserPlus } from '@tabler/icons-react';
import { useState } from 'react';
import { Badge, Button, Row, Screen, Section, SettingRows, useSession } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useNever } from '../overview/useNever.ts';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { UserRow } from './types.ts';
import { useReread } from './useReread.ts';
import { AddUserSheet, UserSheet } from './UserSheets.tsx';

/** Accounts: add, delete, administrator, new password; the automatic login stands below. */
export function UsersPage() {
  const { actions, state } = useSession();
  const [adding, setAdding] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);
  const { data, error, stale, reload } = useReread<{ rows: UserRow[] }>('users');
  const found = data?.rows.find((row) => row.name === picked);
  const shut = error?.code === 'locked' || error?.code === 'need_pin_setup';
  const never = useNever();
  return (
    <Screen title="Users" actions={!shut && actions.has('user.add') && <Button icon={IconUserPlus} disabled={!data || state === 'offline'} onClick={() => setAdding(true)}>Add</Button>}>
      {data && <Silent />}
      {!data && <Unread error={error} again={reload} />}
      {data && (
        <>
          <Trouble error={error} again={reload} />
          <div className={css.stale} data-stale={stale || undefined}>
            <Section>
              {data.rows.map((user) => (
                <Row key={user.name} title={user.name} note={[user.full, user.admin ? 'administrator' : ''].filter(Boolean).join(', ') || undefined}
                  value={user.me ? <Badge>desktop user</Badge> : undefined} onClick={() => setPicked(user.name)} />
              ))}
              {!data.rows.length && <Row title="No accounts of people." />}
            </Section>
          </div>
        </>
      )}
      {/* While the accounts wait or the PC is locked, that is said once, above. */}
      {!never && (data || (error && !shut)) && <div className={css.block}><SettingRows panel="users" /></div>}
      {adding && data && <AddUserSheet taken={data.rows.map((row) => row.name)} onClose={() => setAdding(false)} onDone={reload} />}
      {found && <UserSheet user={found} onClose={() => setPicked(null)} onDone={reload} />}
    </Screen>
  );
}
