import { useEffect, useRef } from 'react';
import { ErrorState, Loading, replace, toast, usePc, useSession } from '../../../core/index.ts';
import css from '../claude.module.css';
import { useDetail, useStopping } from '../hooks/useClaude.ts';
import { placeOf } from '../lib/reach.ts';
import { Head } from './Head.tsx';
import { Running } from './Running.tsx';

/** One session, by its key. When it is not there any more, whoever ended it, the list comes back. */
export function SessionView({ id }: { id: string }) {
  const { name } = usePc();
  const { state } = useSession();
  const { detail, gone, error } = useDetail(id);
  const stopping = useStopping(id);
  const stopped = useRef(false);
  if (stopping) stopped.current = true;
  useEffect(() => {
    if (!gone) return;
    toast(stopped.current ? 'Stopped.' : 'This session has ended.', 'info', name);
    replace(placeOf(name));
  }, [gone, name]);
  if (!detail) return <div className={css.scroll}>{error ? <ErrorState error={error} /> : <Loading shape="block" />}</div>;
  return (
    <div className={css.scroll} data-old={state !== 'ready' || undefined}>
      <Head label={detail.label} folder={detail.folder} />
      <Running detail={detail} />
    </div>
  );
}
