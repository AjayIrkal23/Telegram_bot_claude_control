import { IconDeviceDesktopOff } from '@tabler/icons-react';
import { useState } from 'react';
import { Empty, Screen, usePc, useSession } from '../../core/index.ts';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { AllScreens } from './AllScreens.tsx';
import { readKept, useKept } from './kept.ts';
import { Live } from './Live.tsx';
import { ALL } from './parts/MonitorMap.tsx';
import type { Monitor } from './types/wire.ts';
import { overText } from './words.ts';

/** Which monitor: the one he had last on this device, else the first of the desk; or all of them. */
export function ScreenPage() {
  const pc = usePc();
  const { caps, state } = useSession();
  const { data, error, again } = useAsked<{ rows: Monitor[] }>('monitors');
  const [, keep] = useKept(pc.name);
  const [chosen, setChosen] = useState<string | null>(() => readKept(pc.name).monitor);
  const rows = data?.rows ?? [];
  const nobody = <Screen fill><Empty icon={IconDeviceDesktopOff} text={overText('logout', pc.name, '')} /></Screen>;

  if (!rows.length) {
    if (state === 'ready' && caps.desktop === false) return nobody;
    return data && !error ? nobody : <Screen fill><Unread error={error} again={again} shape="block" /></Screen>;
  }
  const choose = (id: string) => {
    setChosen(id);
    if (id !== ALL) keep({ monitor: id });
  };
  if (chosen === ALL && rows.length > 1) return <Screen fill><AllScreens rows={rows} onMonitor={choose} /></Screen>;
  const monitor = rows.find(({ id }) => id === chosen) ?? rows.find(({ primary }) => primary) ?? rows[0];
  // Not one `Live` for each monitor: changing the monitor would leave the full screen.
  return <Screen fill><Live rows={rows} monitor={monitor} onMonitor={choose} /></Screen>;
}
