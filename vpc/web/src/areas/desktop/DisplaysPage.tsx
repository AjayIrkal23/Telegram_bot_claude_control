import { useState } from 'react';
import { Button, Empty, ErrorState, Loading, Row, Screen, Section, useAct, usePc, useSession, useTopic } from '../../core/index.ts';
import { Arrangement } from './Arrangement.tsx';
import { draftOf, toLayout, type Item } from './displayModel.ts';
import { FreshRows } from './FreshRows.tsx';
import { MonitorSheet } from './MonitorSheet.tsx';
import type { Displays } from './types.ts';
import css from './desktop.module.css';

/** The arrangement and the night light. What he applies goes back by itself unless he keeps it (the bar of the core). */
export function DisplaysPage() {
  const pc = usePc();
  const session = useSession();
  const act = useAct();
  const { data, error, stale } = useTopic<Displays>('displays', { panel: 'displays' });
  const monitors = data?.monitors ?? [];
  const real = JSON.stringify(draftOf(monitors));
  // What he changed belongs to what the PC had then; when the PC changes, he starts again from what it has.
  const [draft, setDraft] = useState<{ from: string; items: Item[] } | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const items = draft?.from === real ? draft.items : draftOf(monitors);
  const dirty = draft?.from === real && JSON.stringify(draft.items) !== real;
  const edit = (next: Item[]) => setDraft({ from: real, items: next });
  const waits = ((session as unknown as { changes?: { kind: string }[] }).changes ?? []).some(({ kind }) => kind !== 'count');

  return (
    <Screen title="Displays">
      {!data && (error ? <ErrorState error={error} /> : <Loading shape="block" />)}
      {data && !monitors.length && <Empty text={`Nobody is logged in at ${pc.name}, so there is no desktop.`} />}
      {data && monitors.length > 0 && (
        <div className={css.block} data-stale={stale || undefined}>
          <Arrangement items={items} monitors={monitors} layoutMode={data.layout_mode} onChange={edit} onOpen={setOpen} />
          <Section title="Monitors">
            {items.map((item) => {
              const monitor = monitors.find((m) => m.connector === item.connector);
              if (!monitor) return null;
              const mode = monitor.modes.find((m) => m.id === item.mode);
              return (
                <Row key={item.connector} title={monitor.name} onClick={() => setOpen(item.connector)}
                  note={!item.enabled ? 'Off' : item.mirror_of ? 'Mirror' : item.primary ? 'Main display' : undefined}
                  value={item.enabled && mode ? `${mode.w} × ${mode.h}` : undefined} />
              );
            })}
          </Section>
          <div className={css.buttons}>
            <Button kind="primary" disabled={!dirty || waits} onClick={() => act('display.apply', { layout: toLayout(items) })}>Apply</Button>
            {dirty && <Button onClick={() => setDraft(null)}>Start again</Button>}
          </div>
        </div>
      )}
      <FreshRows panel="displays" />
      {data && (
        <MonitorSheet connector={open} items={items} monitors={monitors} layoutMode={data.layout_mode} onChange={edit}
          onClose={() => setOpen(null)} />
      )}
    </Screen>
  );
}
