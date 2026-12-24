import { useEffect, useRef } from 'react';
import { useTopic, type Job } from '../../../core/index.ts';

/** The job whose id an action has answered with. Its rows come with the topic `jobs` alone. */
export function useJob<Row>(id: string | null, onEnd?: (job: Job) => void): (Omit<Job, 'rows'> & { rows: Row[] }) | null {
  const { data } = useTopic<{ rows: Job[] }>('jobs', {}, { pause: !id });
  const job = (id && data?.rows.find((one) => one.id === id)) || null;
  const end = useRef(onEnd);
  end.current = onEnd;
  const over = useRef<string | null>(null);
  useEffect(() => {
    if (!job || job.state === 'running' || over.current === job.id) return;
    over.current = job.id;
    end.current?.(job);
  }, [job]);
  return job && { ...job, rows: (job.rows ?? []) as Row[] };
}
