import { Button, Choice, Row, Section, SliderRow, Toggle, useAct, usePc, useSession } from '../../core/index.ts';
import { DevicePage, useHas } from './common.tsx';
import css from './dev.module.css';
import type { Card, Endpoint, Sound, Stream } from './types.ts';

export function SoundPage() {
  return <DevicePage<Sound> title="Sound" topic="sound">{(data) => <Inside data={data} />}</DevicePage>;
}

const percent = (value: number): string => `${Math.round(value)} %`;

function Inside({ data }: { data: Sound }) {
  const act = useAct();
  const has = useHas();
  const pc = usePc();
  const { caps } = useSession();
  const max = data.overamp ? 150 : 100;
  return (
    <>
      {!caps.sound_out && <p className={css.note}>{pc.name} has no sound output; volume controls its dummy device.</p>}
      {data.sinks.map((sink) => <Device key={sink.ref} kind="sink" device={sink} max={max} canTest={Boolean(caps.sound_out) && Boolean(sink.hardware)} title="Output" />)}
      {data.sources.map((source) => <Device key={source.ref} kind="source" device={source} max={max} title="Input" />)}
      {!data.sinks.length && <p className={css.note}>There is no sound output.</p>}
      <Programs streams={data.streams} sinks={data.sinks} max={max} />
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

function Device({ kind, device, max, canTest, title }: { kind: 'sink' | 'source'; device: Endpoint; max: number; canTest?: boolean; title: string }) {
  const act = useAct();
  const has = useHas();
  const ref = { kind, ref: device.ref };
  const ports = device.ports.map((p) => ({ v: p.ref, label: p.name, absent: p.available ? undefined : 'Nothing is plugged in' }));
  return (
    <div className={css.block}>
      <Section title={`${title}: ${device.name}`}>
        {has('sound.volume') && (
          <SliderRow label="Volume" value={Math.round(device.volume * 100)} min={0} max={max} mark={100} format={percent} live
            onChange={(v) => act('sound.volume', { ...ref, value: v / 100 })}
            end={has('sound.mute') ? <Toggle label={`Mute ${device.name}`} checked={device.mute} onChange={(on) => act('sound.mute', { ...ref, on })} /> : undefined} />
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
            {(['left', 'right'] as const).map((side) => <Button key={side} label={`Test ${side} of ${device.name}`} onClick={() => act('sound.test', { ref: device.ref, side })}>{`Test ${side}`}</Button>)}
          </div>
        )}
      </Section>
    </div>
  );
}

function Programs({ streams, sinks, max }: { streams: Stream[]; sinks: Endpoint[]; max: number }) {
  const act = useAct();
  const has = useHas();
  if (!streams.length) return null;
  return (
    <div className={css.block}>
      <Section title="Programs that play">
        {streams.map((s) => {
          const ref = { kind: 'stream', ref: String(s.index) };
          return (
            <div key={s.index}>
              {has('sound.volume') && (
                <SliderRow label={s.app} value={Math.round(s.volume * 100)} min={0} max={max} mark={100} format={percent}
                  onChange={(v) => act('sound.volume', { ...ref, value: v / 100 })}
                  end={has('sound.mute') ? <Toggle label={`Mute ${s.app}`} checked={s.mute} onChange={(on) => act('sound.mute', { ...ref, on })} /> : undefined} />
              )}
              {sinks.length > 1 && has('sound.move') && (
                <Choice label={`${s.app} plays on`} value={s.sink} options={sinks.map((o) => ({ v: o.ref, label: o.name }))} onChange={(sink) => act('sound.move', { stream: s.index, sink })} />
              )}
            </div>
          );
        })}
      </Section>
    </div>
  );
}

function Cards({ cards }: { cards: Card[] }) {
  const act = useAct();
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
