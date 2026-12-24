import css from '../claude.module.css';
import { useNow } from '../lib/reach.ts';

/** Something that takes its time, with the seconds it has taken (`since` in ms). A screen reader hears the sentence once. */
export function Waits({ text, since }: { text: string; since: number }) {
  const now = useNow();
  const seconds = Math.round((now - since) / 1000);
  return (
    <p className={css.says}>
      <span role="status">{text}</span>
      {seconds > 0 && seconds < 600 && <span className={css.seconds} aria-hidden="true"> {seconds} s</span>}
    </p>
  );
}
