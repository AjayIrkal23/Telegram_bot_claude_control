import { useEffect, useRef, useState } from 'react';
import { Button, formatWhen, Row, Screen, Section, Spark, useAct, useLinkState, usePc, usePcs, useTopic } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Failed, Strip, useHas, useNet, useQuery } from './common.tsx';
import css from './net.module.css';
import speed from './speed.module.css';
import type { Result, SpeedState } from './types.ts';
import { amount, main, mbit, shared } from './words.ts';

/** Said before a test, when this PC's link already carries enough to take a part of it. */
function Busy() {
  const pc = usePc();
  const port = main(useNet().data);
  const [down, up] = [mbit(port?.rx_bps ?? 0), mbit(port?.tx_bps ?? 0)];
  if (down <= 2 && up <= 2) return null;
  return <p className={css.warn}>{pc.name} is using its line now ({down} Mbit/s down, {up} up). A test would show less than the line can do.</p>;
}

const PHASE = { idle: '', ping: 'Measuring the delay', down: 'Download', up: 'Upload', done: 'Done' };
const running = (state: SpeedState | null): boolean => state !== null && state.phase !== 'idle' && state.phase !== 'done';

/** The speeds of the direction that runs now, as the PC reports them: the live graph of the test. */
function useTrace(state: SpeedState | null): number[] {
  const seen = useRef<{ phase: string; values: number[] }>({ phase: '', values: [] });
  const moving = state && (state.phase === 'down' || state.phase === 'up') ? state : null;
  if (moving && moving.phase !== seen.current.phase) seen.current = { phase: moving.phase, values: [] };
  const [, draw] = useState(0);
  useEffect(() => {
    if (!moving) return;
    seen.current.values = [...seen.current.values, moving.mbps].slice(-60);
    draw((n) => n + 1);
  }, [state]);
  return moving ? seen.current.values : [];
}

/** Both PCs share one line: while the other one tests, this one does not. What a lost PC said last holds nothing up. */
function Other({ name, onBusy }: { name: string; onBusy: (name: string, busy: boolean) => void }) {
  const { data, stale } = useTopic<SpeedState>('speed', {}, { pc: name });
  const busy = !stale && running(data);
  useEffect(() => { onBusy(name, busy); }, [name, busy]);
  return null;
}

export function SpeedPage() {
  const act = useAct();
  const has = useHas();
  const pc = usePc();
  const others = usePcs().filter((one) => one.name !== pc.name);
  const [busy, setBusy] = useState<Record<string, boolean>>({});
  const { data: state, error, stale, again } = useAsked<SpeedState>('speed');
  const gone = useLinkState().state === 'offline';
  const trace = useTrace(state);
  const history = useQuery<{ rows: Result[] }>('speed.history');
  useEffect(() => { if (state?.phase === 'done') void history.reload(); }, [state?.phase]);
  const last = history.data?.rows[0];
  const testing = others.find((one) => busy[one.name])?.name;
  const mine = !stale && running(state);
  const estimate = last ? Math.round((last.bytes_down + last.bytes_up) / 1e6) : null;
  const result = (state?.phase === 'done' ? state.result : null) ?? last;
  // By its time and not by its place: a test that has just ended may not be in the list yet, or never, when the disk is full.
  const earlier = history.data?.rows.filter((one) => one.time !== result?.time) ?? [];
  return (
    <Screen title="Speed test">
      {others.map((one) => <Other key={one.name} name={one.name} onBusy={(name, on) => setBusy((old) => ({ ...old, [name]: on }))} />)}
      {state && <Silent />}
      <Strip />
      {!mine && !stale && !gone && <Busy />}
      {!state && <Unread error={error} again={again} />}
      {state && <Failed error={error} again={again} stale={stale} />}
      {state && has('speed.run') && !gone && (
        <Section note={testing ? `${testing} is testing the same line.` : estimate === null ? 'A test uses a few hundred MB.' : `A test uses about ${estimate} MB.`}>
          {/* Only the phase is read out: the figure changes several times a second. */}
          <div className={speed.phase} aria-live="polite">{mine ? PHASE[state.phase] : ''}</div>
          <div className={speed.gauge}>
            {mine && <p className={speed.figure}>{state.phase === 'ping' ? '—' : `${state.mbps} Mbit/s`}</p>}
            {trace.length > 1 && <div className={css.spark}><Spark label={`${PHASE[state.phase]} speed so far`} values={trace} height={56} /></div>}
            {mine && state.bytes > 0 && <p className={css.note}>{amount(state.bytes)} used so far</p>}
            <Button kind="primary" wide disabled={mine || Boolean(testing)} busy={mine} onClick={() => act('speed.run', {}, { vars: { mb: estimate === null ? 'a few hundred' : String(estimate) } })}>Run</Button>
          </div>
        </Section>
      )}
      {state && <Failed error={history.error} again={history.reload} />}
      {result && <ResultCard result={result} />}
      {earlier.length > 0 && (
        <div className={css.block}>
          <Section title="Earlier">
            {earlier.map((r) => <Row key={r.time} title={`${r.down_mbps} down, ${r.up_mbps} up Mbit/s`} note={[formatWhen(r.time), r.link, shared(r) && 'the line was in use'].filter(Boolean).join(' · ')} />)}
          </Section>
        </div>
      )}
    </Screen>
  );
}

const ms = (value: number | null): string => (value === null ? '—' : `${value} ms`);

function ResultCard({ result }: { result: Result }) {
  const pc = usePc();
  const taken = shared(result);
  return (
    <div className={css.block}>
      {taken && <p className={css.warn}>Something else on {pc.name} used the line during this test ({taken}). The line can do more than shown.</p>}
      <Section title={`Result of ${formatWhen(result.time)}`} note={`Measured at ${pc.name}. Other devices on the same line take their share too.`}>
        <Row title="Download" value={<span className={speed.strong}>{`${result.down_mbps} Mbit/s`}</span>} />
        <Row title="Upload" value={<span className={speed.strong}>{`${result.up_mbps} Mbit/s`}</span>} />
        <Row title="Delay" value={ms(result.idle_ms)} note={`jitter ${result.jitter_ms} ms, ${result.loss_pct === null ? 'loss not measured' : `${result.loss_pct} % lost`}`} />
        <Row title="Delay while loaded" value={ms(result.loaded_down_ms)} note={`download ${ms(result.loaded_down_ms)}, upload ${ms(result.loaded_up_ms)}`} />
        <Row title="Link" note={result.link ?? 'not known'} />
        <Row title="Data used" note={`${amount(result.bytes_down)} down, ${amount(result.bytes_up)} up${result.colo ? `; server in ${result.colo}` : ''}`} />
      </Section>
    </div>
  );
}
