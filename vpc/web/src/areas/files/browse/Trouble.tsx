import { Button, useLink, usePc, type VpcError } from '../../../core/index.ts';
import { tryNow } from '../../../core/pages/Away.tsx';
import css from './browse.module.css';

/** Below a list that was read before: that the PC does not answer now, or why the last look did not work. Without `onRetry` the list is a topic, which comes again by itself. */
export function Trouble({ away, error, onRetry }: { away: boolean; error: VpcError | null; onRetry?: () => void }) {
  const pc = usePc();
  const link = useLink();
  if (!away && !error) return null;
  const again = away ? link && (() => tryNow(link)) : onRetry;
  return (
    <div className={css.strip} role={away ? 'status' : 'alert'}>
      <p>{away ? `${pc.name} does not answer. This is what was seen before.` : error!.msg || `${pc.name} did not answer.`}</p>
      {again && <Button kind="plain" onClick={again}>{away ? 'Try now' : 'Try again'}</Button>}
    </div>
  );
}
