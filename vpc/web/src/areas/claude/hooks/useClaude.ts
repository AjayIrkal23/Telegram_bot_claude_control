import { useCallback, useEffect, useRef, useState } from 'react';
import { useAct, useSession, useTopic, type Job, type VpcError } from '../../../core/index.ts';
import type { OpenRow, SessionDetail, SessionRow, SessionTopic } from '../types/claude.ts';

/** A question to the PC, asked again when it is back and on `reload`. The last answer stays until the next one is there. */
export function useQuery<T>(id: string, args: object = {}): { data: T | null; error: VpcError | null; reload: () => void } {
  const act = useAct();
  const { state, unlocked } = useSession();
  const [turn, setTurn] = useState(0);
  const [found, setFound] = useState<{ data: T | null; error: VpcError | null }>({ data: null, error: null });
  const key = JSON.stringify(args);
  useEffect(() => {
    if (!unlocked || state !== 'ready') return undefined;
    let mine = true;
    act(id, args, { quiet: true }).then(
      (data: T) => { if (mine) setFound({ data, error: null }); },
      (error: VpcError) => { if (mine) setFound((old) => ({ data: old.data, error })); },
    );
    return () => { mine = false; };
  // `key` stands for `args`, which is a new object at every render.
  }, [act, id, key, turn, unlocked, state]);
  return { ...found, reload: useCallback(() => setTurn((n) => n + 1), []) };
}

/** What this PC does for Claude now and has done lately, the newest first. */
export function useJobs(): Job[] {
  const { data } = useTopic<{ rows: Job[] }>('jobs');
  return (data?.rows ?? []).filter(({ kind }) => kind.startsWith('claude.'));
}
export const openRow = (job: Job | undefined): OpenRow | undefined => job?.rows?.[0] as OpenRow | undefined;
/**
 * Whether this session is being stopped, by whichever of his devices. `late`: what the page shows is from before the last job ended, so one
 * that has just been stopped still stands there.
 */
function stops(jobs: Job[], key: string, late: boolean): boolean {
  const last = jobs.find(({ rows }) => (rows?.[0] as { key?: string } | undefined)?.key === key);
  return last?.kind === 'claude.stop' && (last.state === 'running' || (late && last.state === 'done'));
}

/**
 * A topic about the sessions. It is asked anew at the moment when one of our jobs begins or ends, because a subscription answers at once, and
 * otherwise comes every few seconds. Until the new answer is there the last one stands, and `late` says so.
 */
function useFresh<T>(topic: string, args: object, pause = false): { data: T | null; error: VpcError | null; late: boolean } {
  const { state: link } = useSession();
  const now = useJobs().filter(({ state }) => state === 'running').map(({ id }) => id).join(' ');
  const { data, error, stale } = useTopic<T>(topic, now ? { ...args, now } : args, { pause });
  const about = JSON.stringify(args);
  const last = useRef<{ about: string; data: T | null }>({ about, data: null });
  if (last.current.about !== about) last.current = { about, data: null };
  if (data && !stale) last.current.data = data;
  return { data: last.current.data ?? data, error, late: stale && link === 'ready' && !error };
}

export function useSessions(): { rows: SessionRow[] | null; error: VpcError | null; late: boolean } {
  const { data, error, late } = useFresh<{ rows: SessionRow[] }>('claude', {});
  return { rows: data?.rows ?? null, error, late };
}

/** One session with its link and its last lines; `gone` when it is not there any more. */
export function useDetail(key: string | undefined): { detail: SessionDetail | null; gone: boolean; error: VpcError | null } {
  const { data, error } = useFresh<SessionTopic>('claude_session', { key: key ?? '' }, !key);
  const gone = Boolean(data && 'gone' in data);
  return { detail: gone ? null : data as SessionDetail | null, gone, error };
}

/** Whether the session with this key is on its way out, whoever stops it: he in the app, which its jobs say at once, or he in the chat. */
export function useStopping(key: string): boolean {
  const { rows, late } = useSessions();
  return stops(useJobs(), key, late) || Boolean(rows?.find((row) => row.key === key)?.stopping);
}
