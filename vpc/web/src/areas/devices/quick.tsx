import { IconBluetooth, IconBluetoothOff, IconVolume, IconVolumeOff } from '@tabler/icons-react';
import { QuickSwitch, SliderRow, usePc, useSession, useTopic, type Quick } from '../../core/index.ts';
import { stopsNote } from './bluetooth.ts';
import { mark, reach, useHas } from './common.tsx';
import css from './dev.module.css';
import { level } from './sound.ts';
import type { Bluetooth, Sound } from './types.ts';
import { useSet } from './useSet.ts';

/** While its state is not known there is no switch: drawn off, it would say that it is off. */
function Radio({ where }: { where: 'overview' | 'home' }) {
  const pc = usePc();
  const act = useSet('bt');
  const has = useHas();
  const { unlocked } = useSession();
  const { data, error } = useTopic<Bluetooth>('bt');
  const on = data?.powered ?? false;
  const connected = data?.devices.filter((d) => d.connected).length ?? 0;
  return (
    <QuickSwitch where={where} icon={IconBluetoothOff} iconOn={IconBluetooth} label="Bluetooth" on={on} to={[pc.name, 'settings', 'bluetooth']}
      value={data ? (on ? (connected ? `${connected} connected` : 'On') : 'Off') : unlocked && !error ? undefined : '—'}
      onToggle={data && has('bt.power') ? () => act('bt.power', { on: !on }, { vars: { note: stopsNote(data) } }) : undefined} />
  );
}

/** The default output: on tap mute, on the overview with its slider below. On Home the switch is only the mute. Without one the row opens its page, which says why. */
function Loudness({ where }: { where: 'overview' | 'home' }) {
  const pc = usePc();
  const act = useSet('sound');
  const has = useHas();
  const { caps, unlocked } = useSession();
  const { data, error } = useTopic<Sound>('sound');
  const out = data?.sinks.find((s) => s.default);
  const audible = out ? !out.mute : false;
  const tile = (
    <QuickSwitch where={where} icon={IconVolumeOff} iconOn={IconVolume} label="Sound" on={audible} to={[pc.name, 'settings', 'sound']} value={data ? level(data, caps) : unlocked && !error ? undefined : '—'}
      onToggle={out && has('sound.mute') ? () => act('sound.mute', { kind: 'sink', ref: out.ref, on: audible }) : undefined} />
  );
  if (where === 'home' || !out || !has('sound.volume')) return tile;
  const max = reach(Boolean(data?.overamp), out.volume);
  return (
    <div className={css.wide}>
      {tile}
      <SliderRow label="Volume" value={Math.round(out.volume * 100)} min={0} max={max} mark={mark(max)} format={(v) => `${v} %`} live
        onChange={(v) => act('sound.volume', { kind: 'sink', ref: out.ref, value: v / 100 })} />
    </div>
  );
}

export const BLUETOOTH: Quick = { order: 20, Component: Radio, needs: ['bluetooth'], home: 'own' };
export const SOUND: Quick = { order: 30, Component: Loudness, home: 'all' };
