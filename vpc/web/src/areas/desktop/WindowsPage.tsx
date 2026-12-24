import { useState } from 'react';
import { Button, Empty, ErrorState, Loading, Row, Screen, Section, Sheet, useAct, usePc, useSession, useTopic } from '../../core/index.ts';
import { letter, useIcons } from './useIcons.ts';
import type { Win } from './types.ts';
import css from './desktop.module.css';

/** The windows of the desktop: show, minimise, close, force quit. A PC that cannot list them yet says when it can. */
export function WindowsPage() {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  const { data, error, stale } = useTopic<{ rows: Win[]; reason?: string }>('windows');
  const [open, setOpen] = useState<number | null>(null);
  const windows = data?.rows ?? [];
  const icons = useIcons(windows.map((w) => w.app));
  const window_ = windows.find((w) => w.id === open);
  const run = (id: string, more: object = {}) => async () => { await act(id, { id: window_!.id }, more); setOpen(null); };

  return (
    <Screen title="Windows">
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {data?.reason && <Empty text={data.reason} />}
      {data && !data.reason && !windows.length && <Empty text={`No window is open on ${pc.name}.`} />}
      {windows.length > 0 && (
        <div data-stale={stale || undefined}>
          <Section>
            {windows.map((w) => (
              <Row key={w.id} title={w.title || 'No title'} onClick={() => setOpen(w.id)}
                lead={icons[w.app] ? <img className={css.icon} src={icons[w.app]} alt="" /> : <span className={css.letter} aria-hidden="true">{letter(w.app || w.title)}</span>}
                note={[`Monitor ${w.monitor + 1}`, w.minimized ? 'minimised' : '', w.focused ? 'in front' : ''].filter(Boolean).join(', ')} />
            ))}
          </Section>
        </div>
      )}
      <Sheet open={Boolean(window_)} onClose={() => setOpen(null)} title={window_?.title || 'Window'} pc={pc.name}>
        {window_ && (
          <div className={css.buttons}>
            <Button kind="primary" onClick={run('windows.activate')}>Show</Button>
            <Button onClick={run('windows.minimize')}>Minimise</Button>
            <Button onClick={run('windows.close')}>Close</Button>
            {actions.has('windows.force_quit') && (
              <Button kind="danger" onClick={run('windows.force_quit', { vars: { title: window_.title } })}>Force quit</Button>
            )}
          </div>
        )}
      </Sheet>
    </Screen>
  );
}
