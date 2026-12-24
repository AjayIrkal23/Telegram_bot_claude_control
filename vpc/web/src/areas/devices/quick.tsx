import { IconBluetooth, IconBluetoothOff, IconVolume, IconVolumeOff } from '@tabler/icons-react';
import { QuickSwitch, SliderRow, useAct, usePc, useSession, useTopic, type Quick } from '../../core/index.ts';
import { stopsNote } from './bluetooth.ts';
import { useHas } from './common.tsx';
import css from './dev.module.css';
import type { Bluetooth, Sound } from './types.ts';

function Radio({ where }: { where: 'overview' | 'home' }) {
  const pc = usePc();
  const act = useAct();
  const has = useHas();
  const { data } = useTopic<Bluetooth>('bt');
  const on = data?.powered ?? false;
  const connected = data?.devices.filter((d) => d.connected).length ?? 0;
  return (
    <QuickSwitch where={where} icon={IconBluetoothOff} iconOn={IconBluetooth} label="Bluetooth" on={on} disabled={!data} to={[pc.name, 'settings', 'bluetooth']}
      value={data ? (on ? (connected ? `${connected} connected` : 'On') : 'Off') : undefined}
      onToggle={has('bt.power') ? () => act('bt.power', { on: !on }, { vars: { note: stopsNote(data) } }) : undefined} />
  );
}

/** The default output: on tap mute, on the overview with its slider below. On Home the switch is only the mute. */
function Loudness({ where }: { where: 'overview' | 'home' }) {
  const pc = usePc();
  const act = useAct();
  const has = useHas();
  const { caps } = useSession();
  const { data } = useTopic<Sound>('sound');
  const out = data?.sinks.find((s) => s.default);
  const audible = out ? !out.mute : false;
  const value = !data ? undefined : !out ? 'No output' : !caps.sound_out ? 'Dummy device' : out.mute ? 'Muted' : `${Math.round(out.volume * 100)} %`;
  const tile = (
    <QuickSwitch where={where} icon={IconVolumeOff} iconOn={IconVolume} label="Sound" on={audible} disabled={!out} to={[pc.name, 'settings', 'sound']} value={value}
      onToggle={out && has('sound.mute') ? () => act('sound.mute', { kind: 'sink', ref: out.ref, on: audible }) : undefined} />
  );
  if (where === 'home' || !out || !has('sound.volume')) return tile;
  return (
    <div className={css.wide}>
      {tile}
      <div className={css.under}>
        <SliderRow label="Volume" value={Math.round(out.volume * 100)} min={0} max={data?.overamp ? 150 : 100} mark={100} format={(v) => `${v} %`} live
          onChange={(v) => act('sound.volume', { kind: 'sink', ref: out.ref, value: v / 100 })} />
      </div>
    </div>
  );
}

export const BLUETOOTH: Quick = { order: 20, Component: Radio, needs: ['bluetooth'], home: 'own' };
export const SOUND: Quick = { order: 30, Component: Loudness, home: 'all' };
