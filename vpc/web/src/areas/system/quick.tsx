import { IconBolt, IconLock, IconScreenShareOff } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { formatDuration, QuickSwitch, useAct, usePc, useSession, useTopic, type Quick, type SettingRow } from '../../core/index.ts';
import { useHas } from './protection.ts';
import type { SessionRow } from './types.ts';

/** " Somebody used it 3 min ago." before a lock or a dark screen on a PC that others use (contracts 10.3, `{note}`). */
export const usedNote = (rows: SessionRow[] | undefined): string => {
  const idle = rows?.map((row) => row.idle_s).filter((value): value is number => value !== null) ?? [];
  const last = idle.length ? Math.min(...idle) : null;
  return last === null || last >= 3600 ? '' : ` Somebody used it ${formatDuration(Math.max(60, last))} ago.`;
};

/** The power mode, read from the rows of the page Power; a tap opens that page, where the three modes stand. */
function PowerMode({ where }: { where: 'overview' | 'home' }) {
  const pc = usePc();
  const { unlocked } = useSession();
  const act = useAct();
  const [mode, setMode] = useState<string | undefined>();
  useEffect(() => {
    let mine = true;
    if (unlocked) {
      act('settings.list', { panel: 'power' }, { quiet: true }).then((rows: SettingRow[]) => {
        const row = Array.isArray(rows) ? rows.find((one) => one.id === 'power.mode') : undefined;
        if (mine) setMode(row?.options?.find((option) => option.v === row.value)?.label ?? 'No modes');
      }, () => { if (mine) setMode('unknown'); });       // the page Power says why
    }
    return () => { mine = false; };
  }, [unlocked, act]);
  // "Power mode" does not fit half a phone beside the chevron; the value names the mode.
  const value = mode ?? (unlocked ? undefined : '—');       // a locked PC is not asked, so nothing is on its way
  return <QuickSwitch where={where} icon={IconBolt} label="Power" value={value} to={[pc.name, 'settings', 'power']} />;
}

/** On a PC that others use both ask first, with when somebody last used it. */
function useNote(): string {
  const pc = usePc();
  const sessions = useTopic<{ rows: SessionRow[] }>('sessions', {}, { pause: !pc.shared });
  return pc.shared ? usedNote(sessions.data?.rows) : '';
}

function ScreensOff({ where }: { where: 'overview' | 'home' }) {
  const act = useAct();
  const note = useNote();
  const has = useHas();
  if (!has('power.screen_off')) return null;
  return <QuickSwitch where={where} icon={IconScreenShareOff} label="Screens off" onToggle={() => act('power.screen_off', {}, { vars: { note } })} />;
}

function Lock({ where }: { where: 'overview' | 'home' }) {
  const act = useAct();
  const note = useNote();
  const has = useHas();
  if (!has('power.lock')) return null;
  return <QuickSwitch where={where} icon={IconLock} label="Lock" onToggle={() => act('power.lock', {}, { vars: { note } })} />;
}

export const QUICK: Quick[] = [
  { order: 60, Component: PowerMode },
  { order: 70, Component: ScreensOff, needs: ['desktop'], home: 'shared' },
  { order: 80, Component: Lock, needs: ['desktop'], home: 'all' },
];
