import { keep } from '../state/keep.ts';
import type { LinkState } from '../types/link.ts';
import type { ActionMeta } from '../types/registry.ts';
import type { Job, Ready } from '../types/wire.ts';

export const started: LinkState = {
  state: 'connecting', unlocked: false, caps: {}, switches: {}, actions: new Map<string, ActionMeta>(), refusal: null, ready: null,
  methods: [], pinSet: true, unlockedUntil: null, rtt: null, lastSeen: null, offlineSince: null, changes: [], jobs: [], ask: null,
  number: null, lookUntil: null, control: true, first: null, temp: false, loginOffered: false,
};

export function withReady(ready: Ready): Partial<LinkState> {
  const unlocked = Boolean(ready.unlocked_until);
  return {
    outdated: undefined, ready, unlocked, unlockedUntil: ready.unlocked_until, methods: ready.methods, pinSet: ready.pin_set,
    // A browser that signed in may look without the unlock, as inside Telegram (25.2).
    state: unlocked || ready.device.door === 'tg' || ready.look_until ? 'ready' : 'locked',
    caps: ready.caps, switches: ready.switches, actions: new Map(ready.registry.map((meta) => [meta.id, meta])),
    lookUntil: ready.look_until ?? null, control: ready.device.control !== false, first: ready.first ?? null, temp: ready.temp ?? ready.device.own === false,
  };
}

export const afterUnlock = (state: LinkState, until: number | null): Partial<LinkState> =>
  ({ state: state.ready ? 'ready' : state.state, unlocked: true, unlockedUntil: until, pinSet: true });

/** What he has set that a locked page needs: yes or no, never a text of his. The PC has the same list (vpc/agent/session.py) and gives the rest after the unlock. */
const WHILE_LOCKED = new Set(['haptics', 'files.awake']);

export const freePrefs = (prefs: Record<string, unknown>): Record<string, unknown> =>
  Object.fromEntries(Object.entries(prefs).filter(([key]) => WHILE_LOCKED.has(key)));

export const withPrefs = ({ ready }: LinkState, prefs: Record<string, unknown>): Partial<LinkState> => ({ ready: ready && { ...ready, prefs } });

/** After a lock. Without anything to forget nothing changes, so that nothing is drawn anew. */
export function withoutPrefs(state: LinkState): Partial<LinkState> {
  const { prefs = {} } = state.ready ?? {};
  return Object.keys(prefs).every((key) => WHILE_LOCKED.has(key)) ? {} : withPrefs(state, freePrefs(prefs));
}

/** An unlocked page that lost its PC does not hear the lock, so it goes by the time that the PC gave. */
export const atItsEnd = (state: LinkState): Partial<LinkState> => (state.unlockedUntil !== null && Date.now() / 1000 > state.unlockedUntil
  ? { ...withoutPrefs(state), unlocked: false, unlockedUntil: null, jobs: [], ask: null } : {});

/** Keeps its place while it runs: the strip names the first one. */
export function withJob(jobs: Job[], job: Job): Job[] {
  if (job.state !== 'running') return jobs.filter(({ id }) => id !== job.id);
  return jobs.some(({ id }) => id === job.id) ? jobs.map((one) => (one.id === job.id ? job : one)) : [...jobs, job];
}

/** Only the time, so that a card can say "offline, last seen 01:40" after a reload. */
export const remember = (host: string): void => keep.setItem(`vpc.seen.${host}`, String(Date.now()));
export const lastSeen = (host: string): number | null => Number(keep.getItem(`vpc.seen.${host}`)) || null;
export const seenHosts = (): string[] => Array.from({ length: keep.length }, (_, at) => keep.key(at) ?? '')
  .filter((key) => key.startsWith('vpc.seen.')).map((key) => key.slice('vpc.seen.'.length));
