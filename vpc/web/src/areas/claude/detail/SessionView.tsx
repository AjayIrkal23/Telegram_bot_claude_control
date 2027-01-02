import { useEffect, useRef } from 'react';
import { replace, toast, usePc, useSession } from '../../../core/index.ts';
import { Silent } from '../../overview/Silent.tsx';
import { Unread } from '../../overview/Unread.tsx';
import css from '../claude.module.css';
import { useDetail, useStopping } from '../hooks/useClaude.ts';
import { placeOf } from '../lib/reach.ts';
import { Head } from './Head.tsx';
import { Running } from './Running.tsx';

/** One session, by its key. When it is not there any more, whoever ended it, the list comes back. */
export function SessionView({ id }: { id: string }) {
  const { name } = usePc();
  const { state } = useSession();
  const { detail, gone, error, again } = useDetail(id);
  const stopping = useStopping(id);
  const stopped = useRef(false);
  if (stopping) stopped.current = true;
  useEffect(() => {
    if (!gone) return;
    toast(stopped.current ? 'Stopped.' : 'This session has ended.', 'info', name);
    replace(placeOf(name));
  }, [gone, name]);
  if (!detail) return <div className={css.scroll}><Unread error={error} again={again} shape="block" /></div>;
  return (
    <div className={css.scroll} data-old={state !== 'ready' || undefined}>
      <div className={css.alone}><Silent /></div>
      <Head label={detail.label} folder={detail.folder} />
      <Running detail={detail} />
    </div>
  );
}
