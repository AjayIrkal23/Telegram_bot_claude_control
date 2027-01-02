import { useState } from 'react';
import { Button, Empty, Row, Screen, Section, useAct, usePc, useSession } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Trouble } from '../system/Trouble.tsx';
import { Arrangement } from './Arrangement.tsx';
import { draftOf, nameOf, toLayout, type Item } from './displayModel.ts';
import { FreshRows } from './FreshRows.tsx';
import { MonitorSheet } from './MonitorSheet.tsx';
import type { Displays } from './types.ts';
import css from './desktop.module.css';

/** The arrangement and the night light. What he applies goes back by itself unless he keeps it (the bar of the core). */
export function DisplaysPage() {
  const pc = usePc();
  const session = useSession();
  const act = useAct();
  const { data, error, stale, again } = useAsked<Displays>('displays', { panel: 'displays' });
  const monitors = data?.monitors ?? [];
  const real = JSON.stringify(draftOf(monitors));
  // What he changed belongs to what the PC had then; when the PC changes, he starts again from what it has.
  const [draft, setDraft] = useState<{ from: string; items: Item[] } | null>(null);
  // Dropped, not only passed over: after the way back the PC has the old values again, and his change would stand there as if it held.
  if (data && draft && draft.from !== real) setDraft(null);
  const [open, setOpen] = useState<string | null>(null);
  const items = draft?.from === real ? draft.items : draftOf(monitors);
  const dirty = draft?.from === real && JSON.stringify(draft.items) !== real;
  const edit = (next: Item[]) => setDraft({ from: real, items: next });
  const waits = session.changes.some(({ kind }) => kind !== 'count');
  // An X server counts the desk in pixels and has one scale for all; Mutter refuses two. With fractional scaling its layout mode is another.
  const oneScale = data?.layout_mode === 2 && Boolean(session.caps.x11);

  return (
    <Screen title="Displays">
      {data && <Silent />}
      {!data && <Unread error={error} again={again} shape="block" />}
      {data && !monitors.length && <Empty text={`Nobody is logged in at ${pc.name}, so there is no desktop.`} />}
      {data && <Trouble error={error} again={again} />}
      {data && monitors.length > 0 && (
        <div className={css.block} data-stale={stale || undefined}>
          <Arrangement items={items} monitors={monitors} layoutMode={data.layout_mode} onChange={edit} onOpen={setOpen} />
          <Section title="Monitors">
            {items.map((item) => {
              const monitor = monitors.find((m) => m.connector === item.connector);
              if (!monitor) return null;
              const mode = monitor.modes.find((m) => m.id === item.mode);
              return (
                <Row key={item.connector} title={nameOf(monitor, monitors)} onClick={() => setOpen(item.connector)}
                  note={!item.enabled ? 'Off' : item.mirror_of ? 'Mirror' : item.primary ? 'Main display' : undefined}
                  value={item.enabled && mode ? `${mode.w} × ${mode.h}` : undefined} />
              );
            })}
          </Section>
          <div className={css.buttons}>
            <Button kind="primary" disabled={!dirty || waits || session.state !== 'ready'} onClick={() => act('display.apply', { layout: toLayout(items) })}>Apply</Button>
            {dirty && <Button onClick={() => setDraft(null)}>Start again</Button>}
          </div>
        </div>
      )}
      {/* In a browser a locked PC refuses the monitors too: that message is enough. */}
      {(data || error?.code !== 'locked') && <FreshRows panel="displays" unread={!data} />}
      {data && (
        <MonitorSheet connector={open} items={items} monitors={monitors} layoutMode={data.layout_mode} oneScale={oneScale} onChange={edit}
          onClose={() => setOpen(null)} />
      )}
    </Screen>
  );
}
