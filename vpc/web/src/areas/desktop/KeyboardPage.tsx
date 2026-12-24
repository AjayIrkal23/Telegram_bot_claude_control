import { ErrorState, Loading, Screen } from '../../core/index.ts';
import { CustomShortcuts } from './CustomShortcuts.tsx';
import { FreshRows, useRowList } from './FreshRows.tsx';
import { Shortcuts } from './Shortcuts.tsx';
import css from './desktop.module.css';

const TYPING = ['sources', 'per_window', 'xkb', 'login_layout', 'overview_key', 'numlock', 'repeat', 'interval', 'delay'];

export function KeyboardPage() {
  const { rows, error, reload } = useRowList('keyboard');
  const custom = rows?.find((row) => row.id === 'custom');
  return (
    <Screen title="Keyboard">
      <FreshRows panel="keyboard" ids={TYPING} />
      {!rows && (error ? <ErrorState error={error} onRetry={reload} /> : <Loading />)}
      {rows && (
        <div className={css.block}>
          {custom && !custom.absent && <CustomShortcuts row={custom} reload={reload} />}
          <Shortcuts rows={rows} reload={reload} />
        </div>
      )}
    </Screen>
  );
}
