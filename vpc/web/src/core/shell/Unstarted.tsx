import { Button } from '../kit/Button.tsx';
import { Logo } from '../kit/Logo.tsx';
import { keep } from '../state/keep.ts';
import { openOutside } from '../telegram/telegram.ts';
import css from './unstarted.module.css';

/** The PCs that a browser which keeps things has reached (`start.tsx`): what this page can name when its settings do not come. */
export const KNOWN = 'vpc.pcs';

type Known = { name: string; host: string };

function known(): { own?: string; others: Known[] } {
  let list: Known[] = [];
  try { list = JSON.parse(keep.getItem(KNOWN) ?? '[]') as Known[]; } catch { /* unreadable: as if nothing was kept */ }
  const own = list.find(({ host }) => host === window.location.host)?.name;
  return { own, others: own ? list.filter(({ host }) => host !== window.location.host) : [] };
}

/**
 * The page came, but not its settings: the PC went away in between. `start.tsx` asks again by itself. `still`: when "Try again"
 * last came to nothing, with the seconds, so that a second press is seen too.
 */
export function Unstarted({ still, onRetry }: { still?: Date; onRetry: () => void }) {
  const { own, others } = known();
  return (
    <div className={css.unstarted} role="alert">
      <Logo size={40} off />
      <b>{own ?? 'The PC'} does not answer</b>
      <p>{still ? `Still no answer at ${still.toLocaleTimeString('en-GB')}.` : 'It may be off, or wait for its disk password.'}</p>
      <Button kind="primary" onClick={onRetry}>Try again</Button>
      {others.map(({ name, host }) => <Button key={host} onClick={() => openOutside(`https://${host}/`)}>Open {name}&apos;s page</Button>)}
    </div>
  );
}
