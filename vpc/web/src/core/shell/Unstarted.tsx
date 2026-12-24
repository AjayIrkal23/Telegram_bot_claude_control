import { Button } from '../kit/Button.tsx';
import { Logo } from '../kit/Logo.tsx';
import css from './shell.module.css';

/** The page came, but not its settings: the PC went away in between. `start.tsx` asks again by itself. */
export function Unstarted({ onRetry }: { onRetry: () => void }) {
  return (
    <div className={css.unstarted} role="alert">
      <Logo size={40} off />
      <b>The PC does not answer</b>
      <p>It may be off, or wait for its disk password.</p>
      <Button kind="primary" onClick={onRetry}>Try again</Button>
    </div>
  );
}
