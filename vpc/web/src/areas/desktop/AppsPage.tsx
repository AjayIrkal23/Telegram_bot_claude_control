import { useState } from 'react';
import { Empty, Screen, SearchField } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Trouble } from '../system/Trouble.tsx';
import { AppSheet } from './AppSheet.tsx';
import { FreshRows, useRowList } from './FreshRows.tsx';
import { letter, useIcons } from './useIcons.ts';
import type { App } from './types.ts';
import css from './desktop.module.css';

/** The installed programs with their icons, those that run marked; then the default apps and what a drive does. */
export function AppsPage() {
  const { data, error, again } = useAsked<{ rows: App[] }>('apps');
  const { rows: settings, reload } = useRowList('apps');
  const [find, setFind] = useState('');
  const [open, setOpen] = useState<string | null>(null);
  // The list comes again only a while after a change, so what he switched at login is remembered here until it does.
  const [switched, setSwitched] = useState<{ of: unknown; on: Record<string, boolean> }>({ of: null, on: {} });
  const locked = error?.code === 'locked';        // then the list goes, as the rows below it do, and the page offers the unlock
  const all = locked ? [] : data?.rows ?? [];
  const shown = all.filter((app) => app.name.toLowerCase().includes(find.trim().toLowerCase()));
  const icons = useIcons(shown.map((app) => app.id));
  const app = all.find((one) => one.id === open);

  return (
    <Screen title="Apps" top={locked ? undefined : <SearchField value={find} onChange={setFind} placeholder="Find an app" />}>
      {data && <Silent />}
      {(!data || locked) && <Unread error={error} again={again} shape="tiles" />}
      {data && !locked && <Trouble error={error} again={again} />}
      {data && !locked && !shown.length && <Empty text={all.length ? 'No app has that name.' : 'No apps were found.'} />}
      {shown.length > 0 && (
        <ul className={css.grid} aria-label="Apps">
          {shown.map((one) => (
            <li key={one.id}>
              <button type="button" className={css.app} onClick={() => setOpen(one.id)}>
                {icons[one.id] ? <img src={icons[one.id]} alt="" /> : <span className={css.letter} aria-hidden="true">{letter(one.name)}</span>}
                <span className={css.name} data-cut>{one.name}</span>
                {one.running && <span className={css.running}>Running</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
      {!locked && <div className={css.block}><FreshRows panel="apps" unread={!data} /></div>}
      {app && (
        <AppSheet key={app.id} app={app} defaults={settings ?? []} onClose={() => setOpen(null)} reload={reload}
          autostart={switched.of === data ? switched.on[app.id] ?? app.autostart : app.autostart}
          onAutostart={(on) => setSwitched((old) => ({ of: data, on: { ...(old.of === data ? old.on : {}), [app.id]: on } }))} />
      )}
    </Screen>
  );
}
