import { useCallback, useEffect, useRef } from 'react';
import { useLink, usePc, useTopic, type Job } from '../../../core/index.ts';

/**
 * The job whose id an action has answered with. Its rows come with the topic `jobs` alone. The PC empties older jobs, then forgets them, and knows none after its
 * service began anew: what was seen of this one stays, and one that is gone while it still ran has ended.
 */
export function useJob<Row>(id: string | null, onEnd?: (job: Job) => void): (Omit<Job, 'rows'> & { rows: Row[] }) | null {
  const { name } = usePc();
  const { data, stale } = useTopic<{ rows: Job[] }>('jobs', {}, { pause: !id });
  const last = useRef<Job | null>(null);
  const seen = last.current?.id === id ? last.current : null;
  const now = (id && data?.rows.find((one) => one.id === id)) || null;
  let job = now ?? seen;
  if (now && now.state !== 'running' && !now.rows?.length && seen?.rows?.length) job = { ...now, rows: seen.rows };
  if (!now && seen?.state === 'running' && data && !stale) job = { ...seen, state: 'failed', line: `${name} ended it before it was through.` };
  const end = useRef(onEnd);
  end.current = onEnd;
  const over = useRef<string | null>(null);
  useEffect(() => {
    last.current = job;
    if (!job || job.state === 'running' || over.current === job.id) return;
    over.current = job.id;
    end.current?.(job);
  }, [job]);
  return job && { ...job, rows: (job.rows ?? []) as Row[] };
}

/** Ends a job that only its own page shows: a new one and leaving do so without a question. That of the registry is for jobs which he sees elsewhere. */
export function useEnd(root: boolean): (id: string | null) => void {
  const link = useLink();
  return useCallback((id) => { if (id) void (root ? link?.root('job.cancel_root', { id }) : link?.request('job.cancel', { id }))?.catch(() => {}); }, [link, root]);
}
