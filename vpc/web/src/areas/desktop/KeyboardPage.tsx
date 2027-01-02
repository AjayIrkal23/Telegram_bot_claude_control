import { Row, Screen, Section, useSession } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useNever } from '../overview/useNever.ts';
import { CustomShortcuts } from './CustomShortcuts.tsx';
import { FreshRows, useRowList } from './FreshRows.tsx';
import { Shortcuts } from './Shortcuts.tsx';
import css from './desktop.module.css';

const TYPING = ['sources', 'per_window', 'xkb', 'login_layout', 'overview_key', 'numlock', 'repeat', 'interval', 'delay'];

export function KeyboardPage() {
  const { unlocked } = useSession();
  const never = useNever();
  const { rows, error, reload } = useRowList('keyboard');
  const custom = rows?.find((row) => row.id === 'custom');
  return (
    <Screen title="Keyboard">
      {/* One loader and one message for both readings; while locked the rows ask for the unlock themselves. */}
      {never || (unlocked && !rows) ? <Unread error={error} again={reload} /> : <><Silent /><FreshRows panel="keyboard" ids={TYPING} /></>}
      {rows && (
        <div className={css.block}>
          {custom && (custom.absent
            ? <Section><Row title={custom.label} absent={custom.absent} /></Section>
            : <CustomShortcuts row={custom} reload={reload} />)}
          <Shortcuts rows={rows} reload={reload} />
        </div>
      )}
    </Screen>
  );
}
