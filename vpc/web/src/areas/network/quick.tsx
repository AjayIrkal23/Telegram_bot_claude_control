import { IconWifi, IconWifiOff } from '@tabler/icons-react';
import { go, QuickSwitch, useAct, usePc, type Quick } from '../../core/index.ts';
import { useHas, useNet } from './common.tsx';
import { onlyWifi } from './words.ts';

/** Wi-Fi on the overview and Home. Where it is the only link, the switch opens the page: there is "Off for a while". */
function Wifi({ where }: { where: 'overview' | 'home' }) {
  const pc = usePc();
  const act = useAct();
  const has = useHas();
  const { data } = useNet();
  const to = [pc.name, 'settings', 'wifi'];
  const on = data?.wifi?.enabled ?? false;
  const locked = on && data !== null && onlyWifi(data.devices);
  return (
    <QuickSwitch where={where} icon={IconWifiOff} iconOn={IconWifi} label="Wi-Fi" on={on} disabled={!data} to={to}
      value={data ? (on ? data.wifi?.ssid ?? 'Not connected' : 'Off') : undefined}
      badge={on && !locked ? '60 s' : undefined}
      onToggle={has('net.wifi.radio') ? () => (locked ? go(to) : act('net.wifi.radio', { on: !on })) : undefined} />
  );
}

export const QUICK: Quick[] = [{ order: 10, Component: Wifi, needs: ['wifi'], home: 'own' }];
