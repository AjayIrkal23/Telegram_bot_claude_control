import { useEffect, useState } from 'react';
import { useAct, useSession, type SettingRow } from '../../../core/index.ts';

/** Whether this PC is set for the left hand (Settings, Mouse). Asked once for each opening; without an answer it is for the right one. */
export function useLeftHanded(): boolean {
  const act = useAct();
  const { unlocked } = useSession();
  const [left, setLeft] = useState(false);
  useEffect(() => {
    if (!unlocked) return undefined;
    let mine = true;
    act('settings.list', { panel: 'mouse' }, { quiet: true }).then((rows?: SettingRow[]) => {
      if (mine && Array.isArray(rows)) setLeft(rows.some(({ id, value }) => id === 'left' && value === true));
    }, () => { /* the usual order is right for nearly everybody */ });
    return () => { mine = false; };
  }, [act, unlocked]);
  return left;
}
