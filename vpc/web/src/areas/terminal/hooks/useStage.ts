import { useEffect, useRef, useState, useSyncExternalStore, type RefObject } from 'react';
import { useAct, usePc, useSession, useSystem } from '../../../core/index.ts';
import { Stage, type StageNeed, type StageState } from '../stage.ts';

const NOTHING = () => () => {};

/** The stage of one terminal, for as long as this page shows it. `on` may be new at every render. */
export function useStage(host: RefObject<HTMLElement | null>, { id, root, touch, font, hidden, on }: {
  id: string; root: boolean | null; touch: boolean; font: number; hidden: boolean; on: StageNeed['on'];
}): { stage: Stage | null; state: StageState | null } {
  const { name } = usePc();
  const act = useAct();
  const { system } = useSystem();
  const { state: session, unlocked } = useSession();
  const [stage, setStage] = useState<Stage | null>(null);
  const latest = useRef(on);
  latest.current = on;

  useEffect(() => {
    if (root === null) return undefined;                          // not known yet whose it is
    const say = Object.fromEntries((Object.keys(latest.current) as (keyof StageNeed['on'])[])
      .map((key) => [key, (...args: never[]) => (latest.current[key] as (...given: never[]) => unknown)(...args)])) as unknown as StageNeed['on'];
    const made = new Stage({ host: host.current!, pc: name, id, root, touch, font, windows: system === 'windows', act, on: say });
    setStage(made);
    return () => { made.stop(); setStage(null); };
  // The font and the system change without a new stage.
  }, [name, id, root, touch, act]);

  useEffect(() => { if (!unlocked) stage?.wipe(); }, [stage, unlocked]);             // also when it ends while the PC does not answer; and before the next line
  useEffect(() => { stage?.allow(session === 'ready' && unlocked, (session === 'ready' || session === 'locked') && !unlocked); }, [stage, session, unlocked]);
  useEffect(() => { stage?.hide(hidden); }, [stage, hidden]);
  useEffect(() => { stage?.font(font); }, [stage, font]);
  useEffect(() => {
    const back = () => { stage?.seen(); if (!document.hidden) stage?.again(); };
    document.addEventListener('visibilitychange', back);
    window.addEventListener('online', back);
    return () => { document.removeEventListener('visibilitychange', back); window.removeEventListener('online', back); };
  }, [stage]);
  const state = useSyncExternalStore(stage?.subscribe ?? NOTHING, stage?.get ?? (() => null));
  return { stage, state };
}
