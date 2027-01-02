import { Button, go } from '../../core/index.ts';
import { usePath } from '../../core/state/nav.ts';
import { end, useTalk } from './conversation.ts';
import css from './talk.module.css';
import { useClock } from './useClock.ts';
import { stillThere } from './words.ts';

/** The line above the tabs of every other page while a conversation runs, wherever he is. */
export function TalkStrip() {
  const talk = useTalk();
  const path = usePath();
  const running = talk && talk.step !== 'over' ? talk : null;
  const time = useClock(running?.since ?? null);
  if (!running || (path[0] === running.pc && path[1] === 'overview' && path[2] === 'talk')) return null;
  return (
    <section className={css.strip} aria-label="Talking">
      <button type="button" className={css.open} onClick={() => go([running.pc, 'overview', 'talk'])}>
        <span>{`Talking with ${running.pc}${time === null ? '' : `, ${time}`}`}</span>
        {running.idle && <span className={css.warn}>{stillThere()}</span>}
      </button>
      <Button onClick={end}>End</Button>
    </section>
  );
}
