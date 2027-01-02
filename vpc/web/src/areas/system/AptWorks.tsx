import { Loading, useSession } from '../../core/index.ts';
import css from './updates.module.css';

/**
 * While apt tries a change out. That takes 18 s on girni, and `Loading` says after 10 s that the PC has not answered, with a "Try again"
 * that throws the answer away. Without a connection `Loading` is right.
 */
export function AptWorks({ children }: { children: string }) {
  const { state } = useSession();
  if (state !== 'ready' && state !== 'locked') return <Loading />;          // a locked PC lists its updates too
  return <p className={css.works} role="status"><i aria-hidden="true" />{children}</p>;
}
