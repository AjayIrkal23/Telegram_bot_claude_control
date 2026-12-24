import { useState } from 'react';
import { Empty, ErrorState, Loading, Screen, SearchField, useTopic } from '../../core/index.ts';
import { AppSheet } from './AppSheet.tsx';
import { FreshRows, useRowList } from './FreshRows.tsx';
import { letter, useIcons } from './useIcons.ts';
import type { App } from './types.ts';
import css from './desktop.module.css';

/** The installed programs with their icons, those that run marked; then the default apps and what a drive does. */
export function AppsPage() {
  const { data, error } = useTopic<{ rows: App[] }>('apps');
  const { rows: settings, reload } = useRowList('apps');
  const [find, setFind] = useState('');
  const [open, setOpen] = useState<string | null>(null);
  const all = data?.rows ?? [];
  const shown = all.filter((app) => app.name.toLowerCase().includes(find.trim().toLowerCase()));
  const icons = useIcons(shown.map((app) => app.id));
  const app = all.find((one) => one.id === open);

  return (
    <Screen title="Apps" top={<SearchField value={find} onChange={setFind} placeholder="Find an app" />}>
      {!data && (error ? <ErrorState error={error} /> : <Loading shape="tiles" />)}
      {data && !shown.length && <Empty text={all.length ? 'No app has that name.' : 'No apps were found.'} />}
      {shown.length > 0 && (
        <ul className={css.grid} aria-label="Apps">
          {shown.map((one) => (
            <li key={one.id}>
              <button type="button" className={css.app} onClick={() => setOpen(one.id)} data-running={one.running || undefined}>
                {icons[one.id] ? <img src={icons[one.id]} alt="" /> : <span className={css.letter} aria-hidden="true">{letter(one.name)}</span>}
                <span>{one.name}</span>
                {one.running && <span className={css.running}>Running</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className={css.block}><FreshRows panel="apps" /></div>
      {app && <AppSheet key={app.id} app={app} defaults={settings ?? []} onClose={() => setOpen(null)} reload={reload} />}
    </Screen>
  );
}
