import { Button, formatWhen, Row, Screen, Section, useAct, useSession } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Trouble } from '../system/Trouble.tsx';
import type { Guard } from './types.ts';
import css from './desktop.module.css';

const word = (state: string) => (state ? state[0].toUpperCase() + state.slice(1) : 'Unknown');

/** Face Guard as the chat shows it: its state, the camera and who it sees; lock, and unlock with the PIN. */
export function GuardPage() {
  const act = useAct();
  const { data, error, stale, again } = useAsked<Guard>('guard');
  const { state } = useSession();
  return (
    <Screen title="Face Guard">
      {data && <Silent />}
      {!data && <Unread error={error} again={again} />}
      {data && (
        <div className={css.block} data-stale={stale || undefined}>
          <Trouble error={error} again={again} />
          <Section>
            <Row title="State" value={word(data.state)} note={data.reason ?? undefined} />
            {data.since ? <Row title="Since" value={formatWhen(data.since)} /> : null}
            {data.paused_until ? <Row title="Paused until" value={formatWhen(data.paused_until)} /> : null}
            <Row title="Camera" value={data.camera === 'ok' ? 'OK' : word(data.camera ?? '')} />
            <Row title="Faces" note={data.faces.length ? data.faces.map((f) => `${f.name} (${f.score.toFixed(2)})`).join(', ') : 'None'} />
          </Section>
          <div className={css.buttons}>
            <Button kind="primary" disabled={state !== 'ready'} onClick={() => act('guard.lock')}>Lock the screen</Button>
            <Button disabled={state !== 'ready'} onClick={() => act('guard.unlock')}>Unlock the screen</Button>
          </div>
        </div>
      )}
    </Screen>
  );
}
