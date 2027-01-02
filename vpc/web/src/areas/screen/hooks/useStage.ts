import { useEffect, useRef, useState, useSyncExternalStore, type RefObject } from 'react';
import { isPhone, ticketSocket, toast, useAct, useLink, usePc, useSession } from '../../../core/index.ts';
import { canGoDirect, openDirect } from '../line/direct.ts';
import { Stage, type InputState } from '../stage.ts';
import type { Kept, ViewerState } from '../types/view.ts';
import type { Monitor } from '../types/wire.ts';
import { BEFORE } from '../viewer.ts';

export type Parts = {
  box: RefObject<HTMLDivElement | null>; canvas: RefObject<HTMLCanvasElement | null>; mark: RefObject<HTMLSpanElement | null>;
  field: RefObject<HTMLTextAreaElement | null>; map: RefObject<HTMLDivElement | null>; small: RefObject<HTMLCanvasElement | null>;
  part: RefObject<HTMLSpanElement | null>;
};
const NOTHING: InputState = { types: false, dragLock: false, relative: false, zoomed: false, latch: {} };
const never = () => () => {};

/** One `Stage` for as long as this monitor is on view, and what of it the page draws. */
export function useStage(monitor: Monitor, parts: Parts, kept: Kept, ask: (text: string) => void): { stage: Stage | null; view: ViewerState; input: InputState } {
  const pc = usePc();
  const act = useAct();
  const link = useLink()!;                                           // the PC of this page
  const { state, unlocked, caps } = useSession();
  const [stage, setStage] = useState<Stage | null>(null);
  const latest = useRef({ kept, ask, act });
  latest.current = { kept, ask, act };

  useEffect(() => {
    const [box, canvas, mark, field] = [parts.box.current!, parts.canvas.current!, parts.mark.current!, parts.field.current!];
    const [map, small, part] = [parts.map.current!, parts.small.current!, parts.part.current!];
    const made = new Stage({
      parts: { box, canvas, mark, field, map, small, part }, link, monitor, phone: isPhone,
      open: (args, asked) => latest.current.act('screen.open', args, { quiet: !asked }),
      socket: (ticket) => ticketSocket(pc.name, '/ws/screen', ticket),
      direct: caps.rtc && canGoDirect() ? openDirect : null,
      warn: (text) => toast(text, 'warn', pc.name),
      mode: () => latest.current.kept.mode,
      quality: () => latest.current.kept.quality,
      cmdIsCtrl: () => IS_MAC && latest.current.kept.cmdIsCtrl,
      ask: (text) => latest.current.ask(text),
    });
    setStage(made);
    return () => { made.stop(); setStage(null); };
  // One stage for each monitor; what changes while it runs comes through `latest`.
  }, [monitor.id, pc.name]);

  // The stream ends with the connection it was opened over, and with the unlock (build-run/P4.md): after either it is opened anew.
  useEffect(() => { void stage?.viewer.start(); }, [stage, state, unlocked]);
  useEffect(() => { stage?.again(); }, [stage, kept.quality]);
  useEffect(() => { stage?.resized(monitor); }, [stage, monitor.w, monitor.h]);

  return {
    stage,
    view: useSyncExternalStore(stage?.viewer.subscribe ?? never, stage?.viewer.get ?? (() => BEFORE)),
    input: useSyncExternalStore(stage?.watch ?? never, stage?.input ?? (() => NOTHING)),
  };
}

export const IS_MAC = !isPhone && /Mac/.test(navigator.userAgent);
