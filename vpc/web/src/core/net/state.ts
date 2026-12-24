import type { LinkState } from '../types/link.ts';
import type { ActionMeta } from '../types/registry.ts';
import type { Ready } from '../types/wire.ts';

export const started: LinkState = {
  state: 'connecting', unlocked: false, caps: {}, switches: {}, actions: new Map<string, ActionMeta>(), refusal: null, ready: null,
  methods: [], pinSet: true, unlockedUntil: null, rtt: null, lastSeen: null, offlineSince: null, changes: [], jobs: [], ask: null,
  number: null,
};

export function withReady(ready: Ready): Partial<LinkState> {
  const unlocked = Boolean(ready.unlocked_until);
  return {
    outdated: undefined, ready, unlocked, unlockedUntil: ready.unlocked_until, methods: ready.methods, pinSet: ready.pin_set,
    state: unlocked || ready.device.door === 'tg' ? 'ready' : 'locked',
    caps: ready.caps, switches: ready.switches, actions: new Map(ready.registry.map((meta) => [meta.id, meta])),
  };
}

export const afterUnlock = (state: LinkState, until: number): Partial<LinkState> =>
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

/** Only the time, so that a card can say "offline, last seen 01:40" after a reload. */
export function remember(host: string): void {
  try {
    localStorage.setItem(`vpc.seen.${host}`, String(Date.now()));
  } catch { /* a private window may refuse it */ }
}

export function lastSeen(host: string): number | null {
  try {
    return Number(localStorage.getItem(`vpc.seen.${host}`)) || null;
  } catch {
    return null;
  }
}
