import { IconWifi, IconWifiOff } from '@tabler/icons-react';
import { go, QuickSwitch, useAct, usePc, useSession, type Quick } from '../../core/index.ts';
import { useHas, useNet } from './common.tsx';
import { onlyWifi } from './words.ts';

/** Wi-Fi on the overview and Home. Where it is the only link, the switch opens the page: there is "Off for a while". */
function Wifi({ where }: { where: 'overview' | 'home' }) {
  const pc = usePc();
  const act = useAct();
  const has = useHas();
  const { unlocked } = useSession();
  const { data, error } = useNet();
  const to = [pc.name, 'settings', 'wifi'];
  const on = data?.wifi?.enabled ?? false;
  const locked = on && data !== null && onlyWifi(data.devices);
  // While its state is not known there is no switch: drawn off, it would say that Wi-Fi is off.
  return (
    <QuickSwitch where={where} icon={IconWifiOff} iconOn={IconWifi} label="Wi-Fi" on={on} to={to}
      value={data ? (on ? data.wifi?.ssid ?? 'Not connected' : 'Off') : unlocked && !error ? undefined : '—'}
      badge={on && !locked ? '60 s' : undefined}
      onToggle={data && has('net.wifi.radio') ? () => (locked ? go(to) : act('net.wifi.radio', { on: !on })) : undefined} />
  );
}

export const QUICK: Quick[] = [{ order: 10, Component: Wifi, needs: ['wifi'], home: 'own' }];
