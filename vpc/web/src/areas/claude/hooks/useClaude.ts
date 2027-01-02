import { useCallback, useEffect, useRef, useState } from 'react';
import { useAct, useSession, useTopic, type Job, type VpcError } from '../../../core/index.ts';
import { store } from '../lib/reach.ts';
import type { OpenRow, SessionDetail, SessionRow, SessionTopic } from '../types/claude.ts';

/** `reload` ends when the answer is there, so that its button works until then, also when the same answer comes back. */
export type Query<T> = { data: T | null; error: VpcError | null; reload: () => Promise<void> };

/** A question to the PC, asked again when it is back and on `reload`. The last answer stays until the next one is there. */
export function useQuery<T>(id: string, args: object = {}): Query<T> {
  const act = useAct();
  const { state, unlocked } = useSession();
  const [turn, setTurn] = useState(0);
  const [found, setFound] = useState<{ data: T | null; error: VpcError | null }>({ data: null, error: null });
  const waiting = useRef<(() => void)[]>([]);
  const key = JSON.stringify(args);
  useEffect(() => {
    const over = () => waiting.current.splice(0).forEach((done) => done());
    if (!unlocked || state !== 'ready') { over(); return undefined; }
    let mine = true;
    act(id, args, { quiet: true }).then(
      (data: T) => { if (mine) { setFound({ data, error: null }); over(); } },
      (error: VpcError) => { if (mine) { setFound((old) => ({ data: old.data, error })); over(); } },
    );
    return () => { mine = false; };
  // `key` stands for `args`, which is a new object at every render.
  }, [act, id, key, turn, unlocked, state]);
  return { ...found, reload: useCallback(() => new Promise<void>((done) => { waiting.current.push(done); setTurn((n) => n + 1); }), []) };
}

/** What this PC does for Claude now and has done lately, the newest first. */
export function useJobs(): Job[] {
  const { data } = useTopic<{ rows: Job[] }>('jobs');
  return (data?.rows ?? []).filter(({ kind }) => kind.startsWith('claude.'));
}
export const openRow = (job: Job | undefined): OpenRow | undefined => job?.rows?.[0] as OpenRow | undefined;

const SHOWS_UP = 5000;          // ms until the list of jobs has one that he has just started
/** Whether a job that was started at `at` (ms) is still to come in the list. One that never does (the agent was started again) keeps no page waiting. */
export function useShowsUp(at: number | undefined, there: boolean): boolean {
  const [, draw] = useState(0);
  const waits = at !== undefined && !there && Date.now() - at < SHOWS_UP;
  useEffect(() => {
    if (!waits) return undefined;
    const timer = window.setTimeout(() => draw((n) => n + 1), SHOWS_UP);
    return () => clearTimeout(timer);
  }, [waits, at]);
  return waits;
}

/**
 * Whether this session is being stopped, by whichever of his devices. `late`: what the page shows is from before the last job ended, so one
 * that has just been stopped still stands there.
 */
function stops(jobs: Job[], key: string, late: boolean): boolean {
  const last = jobs.find(({ rows }) => (rows?.[0] as { key?: string } | undefined)?.key === key);
  return last?.kind === 'claude.stop' && (last.state === 'running' || (late && last.state === 'done'));
}

/** How many ended sessions he has cleared: that is no job, so nothing else says that the list is another one now. */
const cleared = store(0);
/** Takes a session off the list that has ended by itself. */
export function useClear(): (key: string) => Promise<void> {
  const act = useAct();
  return async (key) => { await act('claude.clear', { key }); cleared.set((n) => n + 1); };
}

/**
 * A topic about the sessions. It is asked anew at the moment when one of our jobs begins or ends or he clears one, because a subscription
 * answers at once, and otherwise comes every few seconds. Until the new answer is there the last one stands, and `late` says so. `old`: this
 * page has had no answer yet, `data` is what the app kept from an earlier look. `again`: he asks once more after an error, which stays on
 * the page until the answer is there.
 */
function useFresh<T>(topic: string, args: object, pause = false): { data: T | null; error: VpcError | null; late: boolean; old: boolean; again: () => Promise<void> } {
  const { state: link } = useSession();
  const turn = cleared.use();
  const [asks, setAsks] = useState(0);
  const [held, setHeld] = useState<{ error: VpcError; done: () => void } | null>(null);
  // Every state of a job is a question of its own. A quick job would otherwise lead back to one that still has its answer from before.
  const now = [...useJobs().map(({ id, state }) => `${id}${state[0]}`), ...(turn ? [turn] : []), ...(asks ? [`again ${asks}`] : [])].join(' ');
  const { data, error, stale } = useTopic<T>(topic, now ? { ...args, now } : args, { pause });
  const about = JSON.stringify(args);
  const last = useRef<{ about: string; data: T | null }>({ about, data: null });
  if (last.current.about !== about) last.current = { about, data: null };
  if (data && !stale) last.current.data = data;
  useEffect(() => { if (held && (error || (data && !stale))) { held.done(); setHeld(null); } }, [held, error, data, stale]);
  const again = () => new Promise<void>((done) => { if (error) setHeld({ error, done }); else done(); setAsks(asks + 1); });
  return { data: last.current.data ?? data, error: error ?? held?.error ?? null, late: stale && link === 'ready' && !error, old: !last.current.data, again };
}

export function useSessions(): { rows: SessionRow[] | null; error: VpcError | null; late: boolean; again: () => Promise<void> } {
  const { data, error, late, again } = useFresh<{ rows: SessionRow[] }>('claude', {});
  return { rows: data?.rows ?? null, error, late, again };
}

/**
 * One session with its link and its last lines; `gone` when it is not there any more. The key is made of the folder: that an earlier session
 * of this project had gone says nothing about the one that runs now.
 */
export function useDetail(key: string | undefined): { detail: SessionDetail | null; gone: boolean; error: VpcError | null; again: () => Promise<void> } {
  const { data, error, old, again } = useFresh<SessionTopic>('claude_session', { key: key ?? '' }, !key);
  if (data && !('gone' in data)) return { detail: data, gone: false, error, again };
  return { detail: null, gone: Boolean(data) && !old, error, again };
}

/** Whether the session with this key is on its way out, whoever stops it: he in the app, which its jobs say at once, or he in the chat. */
export function useStopping(key: string): boolean {
  const { rows, late } = useSessions();
  return stops(useJobs(), key, late) || Boolean(rows?.find((row) => row.key === key)?.stopping);
}
