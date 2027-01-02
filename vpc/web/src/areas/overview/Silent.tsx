import { Button, useLink, useLinkState, usePc } from '../../core/index.ts';
import { awayText, tryNow } from '../../core/pages/Away.tsx';
import { newBuild } from '../../core/shell/newBuild.ts';
import css from '../system/system.module.css';
import own from './overview.module.css';

/** Above old values: why nothing comes from the PC, in the words of the line of state, and a button that tries at once where that can help. */
export function Silent() {
  const pc = usePc();
  const link = useLink();
  const now = useLinkState();
  const fresh = Boolean(newBuild.use());
  if (!link || now.state !== 'offline') return null;
  const helps = !now.outdated && !now.changes.some(({ kind }) => kind === 'timed');
  return (
    <div className={`${css.trouble} ${own.beside}`} role="status">
      <p>{awayText(pc.name, now, fresh)}</p>
      {helps && <Button onClick={() => tryNow(link)}>Try now</Button>}
    </div>
  );
}
