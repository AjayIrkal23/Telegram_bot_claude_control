import { Button } from '../kit/Button.tsx';
import css from './shell.module.css';

/** The page came, but not its settings: the PC went away in between. `start.tsx` asks again by itself. */
export function Unstarted({ onRetry }: { onRetry: () => void }) {
  return (
    <div className={css.unstarted} role="alert">
      <p>The PC does not answer. Trying again…</p>
      <Button kind="primary" onClick={onRetry}>Try now</Button>
    </div>
  );
}
