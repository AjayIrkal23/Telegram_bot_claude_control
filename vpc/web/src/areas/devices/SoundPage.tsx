import { Button, Choice, Row, Section, SliderRow, Toggle, useAct, usePc, useSession } from '../../core/index.ts';
import { DevicePage, mark, reach, useHas } from './common.tsx';
import css from './dev.module.css';
import { real } from './sound.ts';
import { TalkDevices } from './TalkDevices.tsx';
import type { Card, Endpoint, Sound, Stream } from './types.ts';
import { useSet } from './useSet.ts';

export function SoundPage() {
  return <DevicePage<Sound> title="Sound" topic="sound">{(data) => <Inside data={data} />}</DevicePage>;
}

/** What stands beside a volume, as on the overview: how loud, or that nothing is heard. */
const loud = (mute: boolean) => (value: number): string => (mute ? 'Muted' : `${Math.round(value)} %`);

function Inside({ data }: { data: Sound }) {
  const act = useSet('sound');
  const has = useHas();
  const pc = usePc();
  const { caps } = useSession();
  const { overamp } = data;
  return (
    <>
      {data.sinks.length > 0 && !data.sinks.some((sink) => real(sink, caps)) && <p className={css.note}>{pc.name} has no sound card.</p>}
      {data.sinks.map((sink) => <Device key={sink.ref} kind="sink" device={sink} overamp={overamp} canTest={Boolean(caps.sound_out) && real(sink, caps)} title="Output" />)}
      {data.sources.map((source) => <Device key={source.ref} kind="source" device={source} overamp={overamp} title="Input" />)}
      {!data.sinks.length && <p className={css.note}>There is no sound output.</p>}
      {!data.sources.length && <p className={css.note}>There is no microphone.</p>}
      <TalkDevices />
      <Programs streams={data.streams} sinks={data.sinks} overamp={overamp} />
      {data.cards.length > 0 && has('sound.profile') && <Cards cards={data.cards} />}
      {has('sound.overamp') && (
        <div className={css.block}>
          <Section>
            <Row title="Louder than 100 %" note="Can distort, and can harm speakers."
              end={<Toggle label="Louder than 100 %" checked={data.overamp} onChange={(on) => act('sound.overamp', { on })} />} />
          </Section>
        </div>
      )}
    </>
  );
}

/** A button with its word, pressed while muted: a switch beside a slider does not say which way is silent. */
function Mute({ name, on, onChange }: { name: string; on: boolean; onChange: (on: boolean) => unknown }) {
  return <Button label={`Mute ${name}`} pressed={on} onClick={() => onChange(!on)}>Mute</Button>;
}

function Device({ kind, device, overamp, canTest, title }:{ kind: 'sink' | 'source'; device: Endpoint; overamp: boolean; canTest?: boolean; title: string }) {
  const act = useSet('sound');
  const play = useAct();
  const has = useHas();
  const ref = { kind, ref: device.ref };
  const ports = device.ports.map((p) => ({ v: p.ref, label: p.name, absent: p.available ? undefined : 'Nothing is plugged in' }));
  const max = reach(overamp, device.volume);
  return (
    <div className={`${css.block} ${css.device}`}>
      <Section title={`${title}: ${device.name}`}>
        {has('sound.volume') && (
          <SliderRow label="Volume" value={Math.round(device.volume * 100)} min={0} max={max} mark={mark(max)} format={loud(device.mute)} live
            onChange={(v) => act('sound.volume', { ...ref, value: v / 100 })}
            end={has('sound.mute') ? <Mute name={device.name} on={device.mute} onChange={(on) => act('sound.mute', { ...ref, on })} /> : undefined} />
        )}
        {device.balance !== undefined && has('sound.balance') && (
          <SliderRow label="Balance" value={Math.round(device.balance * 100)} min={-100} max={100} mark={0}
            format={(v) => (v === 0 ? 'Middle' : `${Math.abs(v)} % ${v < 0 ? 'left' : 'right'}`)} onChange={(v) => act('sound.balance', { ...ref, value: v / 100 })} />
        )}
        {ports.length > 1 && has('sound.port') && <Choice label="Socket" value={device.port} options={ports} onChange={(port) => act('sound.port', { ...ref, port })} />}
        {has('sound.default') && (
          <Row title="Default" note={device.default ? 'In use' : undefined}
            end={device.default ? undefined : <Button label={`Use ${device.name}`} onClick={() => act('sound.default', ref, { vars: { name: device.name } })}>Use</Button>} />
        )}
        {canTest && has('sound.test') && (
          <div className={css.buttons}>
            {(['left', 'right'] as const).map((side) => <Button key={side} label={`Test ${side} of ${device.name}`} onClick={() => play('sound.test', { ref: device.ref, side })}>{`Test ${side}`}</Button>)}
          </div>
        )}
      </Section>
    </div>
  );
}

function Programs({ streams, sinks, overamp }: { streams: Stream[]; sinks: Endpoint[]; overamp: boolean }) {
  const act = useSet('sound');
  const has = useHas();
  if (!streams.length) return null;
  return (
    <div className={css.block}>
      <Section title="Programs that play">
        {streams.map((s) => {
          const ref = { kind: 'stream', ref: String(s.index) };
          const max = reach(overamp, s.volume);
          return (
            <div key={s.index}>
              {has('sound.volume') && (
                <SliderRow label={s.app} value={Math.round(s.volume * 100)} min={0} max={max} mark={mark(max)} format={loud(s.mute)}
                  onChange={(v) => act('sound.volume', { ...ref, value: v / 100 })}
                  end={has('sound.mute') ? <Mute name={s.app} on={s.mute} onChange={(on) => act('sound.mute', { ...ref, on })} /> : undefined} />
              )}
              {sinks.length > 1 && has('sound.move') && (
                // The promise is not handed back: the kit's ring would stand where the value is, and the row would shrink.
                <Choice label={`${s.app} plays on`} value={s.sink || null} options={sinks.map((o) => ({ v: o.ref, label: o.name }))}
                  onChange={(sink) => { void act('sound.move', { stream: s.index, sink }).catch(() => {}); }} />
              )}
            </div>
          );
        })}
      </Section>
    </div>
  );
}

function Cards({ cards }: { cards: Card[] }) {
  const act = useSet('sound');
  return (
    <div className={css.block}>
      <Section title="Sound cards">
        {cards.map((c) => (
          <Choice key={c.ref} label={c.name} value={c.profile} onChange={(profile) => act('sound.profile', { card: c.ref, profile })}
            options={c.profiles.map((p) => ({ v: p.ref, label: p.name, absent: p.available ? undefined : 'Not plugged in' }))} />
        ))}
      </Section>
    </div>
  );
}
