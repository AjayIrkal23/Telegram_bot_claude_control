import { useState } from 'react';
import { Button, Empty, Row, Screen, Section, Sheet, useAct, usePc, useSession } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Trouble } from '../system/Trouble.tsx';
import { letter, useIcons } from './useIcons.ts';
import type { Win } from './types.ts';
import css from './desktop.module.css';

/** "Nautilus" of "org.gnome.Nautilus.desktop". */
const program = (app: string) => app.replace(/\.desktop$/, '').split('.').pop() ?? '';

/** The windows of the desktop: show, minimise, close, force quit. A PC that cannot list them yet says when it can. */
export function WindowsPage() {
  const pc = usePc();
  const act = useAct();
  const { actions } = useSession();
  const { data: last, error, stale, again } = useAsked<{ rows: Win[]; reason?: string }>('windows');
  const data = error?.code === 'locked' ? null : last;            // a title can hold a name or a subject: not on view while the PC is locked
  const [open, setOpen] = useState<number | null>(null);
  const windows = data?.rows ?? [];
  const icons = useIcons(windows.map((w) => w.app));
  const window_ = windows.find((w) => w.id === open);
  const run = (id: string, more: object = {}) => async () => { await act(id, { id: window_!.id }, more); setOpen(null); };

  return (
    <Screen title="Windows">
      {data && <Silent />}
      {!data && <Unread error={error} again={again} />}
      {data && <Trouble error={error} again={again} />}
      {data?.reason && <Empty text={data.reason} />}
      {data && !data.reason && !windows.length && <Empty text={`No window is open on ${pc.name}.`} />}
      {windows.length > 0 && (
        <div data-stale={stale || undefined}>
          <Section>
            {windows.map((w) => (
              <Row key={w.id} title={w.title || 'No title'} onClick={() => setOpen(w.id)}
                lead={icons[w.app] ? <img className={css.icon} src={icons[w.app]} alt="" /> : <span className={css.letter} aria-hidden="true">{letter(program(w.app) || w.title)}</span>}
                note={[`Monitor ${w.monitor + 1}`, w.minimized ? 'minimised' : '', w.focused ? 'in front' : ''].filter(Boolean).join(', ')} />
            ))}
          </Section>
        </div>
      )}
      {window_ && (
        <Sheet open onClose={() => setOpen(null)} title={window_.title || 'No title'} pc={pc.name}>
          <i className={css.named} hidden />
          <div className={css.buttons}>
            <Button kind="primary" onClick={run('windows.activate')}>Show</Button>
            <Button onClick={run('windows.minimize')}>Minimise</Button>
            <Button onClick={run('windows.close')}>Close</Button>
            {actions.has('windows.force_quit') && (
              // `name`: a protected program is asked about anew, by proc.protected.
              <Button kind="danger" onClick={run('windows.force_quit', { vars: { title: window_.title || 'the window', name: window_.title || window_.app } })}>Force quit</Button>
            )}
          </div>
        </Sheet>
      )}
    </Screen>
  );
}
