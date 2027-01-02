import { IconBellOff, IconMoon } from '@tabler/icons-react';
import { QuickSwitch, useAct, usePc, useSession, useTopic, type AreaDef, type Quick } from '../../core/index.ts';
import type { Displays } from './types.ts';

/** A switch of the desktop's settings; while its state is not known (not unlocked) it only opens its page. */
const settingSwitch = (label: string, icon: AreaDef['icon'], id: string, field: 'night' | 'dnd', page: string) =>
  function SettingSwitch({ where }: { where: 'overview' | 'home' }) {
    const pc = usePc();
    const { unlocked } = useSession();
    const act = useAct();
    const { data } = useTopic<Displays>('displays');
    const on = data?.[field] ?? null;
    const toggle = () => act('settings.set', { id, value: JSON.stringify(on !== true) }, { vars: { label, note: '' } });
    return (
      <QuickSwitch where={where} icon={icon} label={label} on={on === true} to={[pc.name, 'settings', page]}
        value={on === null ? (unlocked ? undefined : '—') : on ? 'On' : 'Off'} onToggle={on === null ? undefined : toggle} />
    );
  };

export const NIGHT: Quick[] = [{ order: 40, needs: ['gnome'], Component: settingSwitch('Night light', IconMoon, 'night.on', 'night', 'displays') }];
export const DND: Quick[] = [{ order: 50, needs: ['gnome'], Component: settingSwitch('Do not disturb', IconBellOff, 'dnd', 'dnd', 'notifications') }];
