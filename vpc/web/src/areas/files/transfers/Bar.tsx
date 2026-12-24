import { percent } from './lib/words.ts';
import css from './strip.module.css';

/** How much of a transfer is there. */
export function Bar({ part, label }: { part: number; label: string }) {
  return (
    <span className={css.bar} role="progressbar" aria-label={label} aria-valuenow={Math.floor(part * 100)} aria-valuetext={percent(part)}>
      <i style={{ width: `${part * 100}%` }} />
    </span>
  );
}
