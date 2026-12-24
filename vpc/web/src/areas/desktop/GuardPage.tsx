import { Button, ErrorState, formatWhen, Loading, Row, Screen, Section, useAct, usePc, useTopic } from '../../core/index.ts';
import type { Guard } from './types.ts';
import css from './desktop.module.css';

const word = (state: string) => (state ? state[0].toUpperCase() + state.slice(1) : 'Unknown');

/** Face Guard as the chat shows it: its state, the camera and who it sees; lock, and unlock with the PIN. */
export function GuardPage() {
  const pc = usePc();
  const act = useAct();
  const { data, error, stale } = useTopic<Guard>('guard');
  return (
    <Screen title="Face Guard">
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {data && (
        <div className={css.block} data-stale={stale || undefined}>
          {error && <p className={css.note} role="alert">{error.msg}</p>}
          <Section title={`Face Guard of ${pc.name}`}>
            <Row title="State" value={word(data.state)} note={data.reason ?? undefined} />
            {data.since ? <Row title="Since" value={formatWhen(data.since)} /> : null}
            {data.paused_until ? <Row title="Paused until" value={formatWhen(data.paused_until)} /> : null}
            <Row title="Camera" value={data.camera ?? 'Unknown'} />
            <Row title="Faces" note={data.faces.length ? data.faces.map((f) => `${f.name} (${f.score.toFixed(2)})`).join(', ') : 'None'} />
          </Section>
          <div className={css.buttons}>
            <Button kind="primary" onClick={() => act('guard.lock')}>Lock the screen</Button>
            <Button onClick={() => act('guard.unlock')}>Unlock the screen</Button>
          </div>
        </div>
      )}
    </Screen>
  );
}
