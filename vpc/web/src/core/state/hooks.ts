import { createContext, useCallback, useContext, useEffect, useMemo, useState, useSyncExternalStore } from 'react';
import type { VpcError } from '../net/error.ts';
import { started } from '../net/state.ts';
import type { Link, LinkState, TopicState } from '../types/link.ts';
import type { Pc, PcName, Session } from '../types/pc.ts';
import { findLink, getConfig, getLinks } from './app.ts';

export const PcContext = createContext<PcName | null>(null);
/** On a PC's page a topic that needs the unlock asks for it; on Home the card says it. */
export const NeedUnlockContext = createContext<(() => void) | null>(null);

export const usePcs = (): Pc[] => getConfig().pcs;

/** The PC of the screen. On Home, where there is none, the first one. */
export function usePc(): Pc {
  const name = useContext(PcContext);
  const pcs = usePcs();
  return pcs.find((pc) => pc.name === name) ?? pcs[0];
}

export function useLink(name?: PcName): Link | undefined {
  const own = usePc();
  return findLink(name ?? own.name);
}

const nothing = () => () => {};
const unreachable: LinkState = { ...started, state: 'offline' };

/** Everything the core knows of a PC. A PC that this page may not reach reads as offline. */
export function useLinkState(name?: PcName): LinkState {
  const link = useLink(name);
  return useSyncExternalStore(link?.subscribe ?? nothing, link?.get ?? (() => unreachable));
}

const onAny = (draw: () => void) => {
  const ends = getLinks().map((link) => link.subscribe(draw));
  return () => ends.forEach((end) => end());
};
let states: Map<PcName, LinkState> = new Map();
/** The same map for as long as nothing in it has changed. */
function allStates(): Map<PcName, LinkState> {
  const links = getLinks();
  const same = links.length === states.size && links.every((link) => states.get(link.pc.name) === link.get());
  if (!same) states = new Map(links.map((link) => [link.pc.name, link.get()]));
  return states;
}

export const useAllStates = (): Map<PcName, LinkState> => useSyncExternalStore(onAny, allStates);

export const useSession = (pc?: PcName): Session => useLinkState(pc);

const NO_TOPIC: TopicState = { data: null, error: null, stale: true, at: null };

/** Like `useTopic`, with the moment of the last value. Never opens the unlock sheet. */
export function useTopicState(topic: string, args?: object, opts: { pc?: PcName; pause?: boolean } = {}): TopicState {
  const link = useLink(opts.pc);
  const key = JSON.stringify(args ?? {});
  const paused = opts.pause ?? false;
  // `key` stands for `args`, which is a new object at every render.
  const handle = useMemo(() => link?.topic(topic, args) ?? null, [link, topic, key]);
  const watch = useCallback((listener: () => void) => (paused || !handle ? () => {} : handle.subscribe(listener)), [handle, paused]);
  return useSyncExternalStore(watch, handle?.get ?? (() => NO_TOPIC));
}

/** Subscribes while mounted and visible. `stale`: the values are old, show them greyed. */
export function useTopic<T>(topic: string, args?: object, opts?: { pc?: PcName; pause?: boolean }):
  { data: T | null; error: VpcError | null; stale: boolean } {
  const { data, error, stale } = useTopicState(topic, args, opts);
  const needUnlock = useContext(NeedUnlockContext);
  const locked = error?.code === 'locked';
  useEffect(() => { if (locked) needUnlock?.(); }, [locked, needUnlock]);
  return { data: data as T | null, error, stale };
}

/** The present second, for what counts up or down. Stands still while `on` is false. */
export function useNow(on = true, every = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!on) return undefined;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), every);
    return () => clearInterval(timer);
  }, [on, every]);
  return now;
}

/** Touching, typing or clicking anywhere in the app keeps the unlock of the PC on view; on Home that of all. */
export function useActivity(): void {
  const name = useContext(PcContext);
  useEffect(() => {
    const report = () => (name ? [findLink(name)] : getLinks()).forEach((link) => link?.active());
    const events = ['pointerdown', 'keydown', 'wheel', 'touchmove'] as const;
    events.forEach((event) => window.addEventListener(event, report, { capture: true, passive: true }));
    return () => events.forEach((event) => window.removeEventListener(event, report, { capture: true }));
  }, [name]);
}
