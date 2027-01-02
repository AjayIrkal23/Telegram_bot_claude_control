import { Button, go, tg, useLink, useLinkState, usePc, useTopic } from '../../core/index.ts';
import { awayText } from '../../core/pages/Away.tsx';
import { newBuild } from '../../core/shell/newBuild.ts';
import { start, useTalk } from './conversation.ts';
import css from './talk.module.css';
import type { TalkTopic } from './types.ts';
import { useClock } from './useClock.ts';
import { idleLine } from './words.ts';

/** His first name, for the notice at the PC. A browser has none, and the PC then takes the one that it kept. */
const firstName = (): string | undefined => Array.from(tg?.initDataUnsafe?.user?.first_name ?? '').slice(0, 40).join('') || undefined;

/** "Talk" with one line below, first of the quick switches and on the page itself (`again`: after a conversation). Grey is only grey. */
export function TalkButton({ again }: { again?: boolean; where?: 'overview' | 'home' }) {
  const pc = usePc();
  const link = useLink();
  const now = useLinkState();
  const { actions, ready, state } = now;
  const fresh = Boolean(newBuild.use());
  const talk = useTalk();
  const { data: told, error } = useTopic<TalkTopic>('talk');
  // Old figures of a PC that does not answer count as none: a tap would ask for the microphone for nothing.
  const data = state === 'ready' || state === 'locked' ? told : null;
  const running = talk && talk.pc === pc.name && talk.step !== 'over' ? talk : null;
  const time = useClock(running?.since ?? null);
  if (!link || !actions.has('talk.open')) return null;
  const own = ready?.device.id;
  const on = running || (data?.ready && (!data.by || data.by === own));
  const tap = () => {
    void start(link, firstName());      // in the tap itself: a phone allows sound only there
    go([pc.name, 'overview', 'talk']);
  };
  const away = state === 'offline' && `${awayText(pc.name, now, fresh)}.`;
  const line = !running ? idleLine(data, own, away, error) : time === null ? 'Talking' : `Talking, ${time}`;
  return (
    <div className={css.button}>
      <Button wide disabled={!on} onClick={tap}>{again ? 'Talk again' : 'Talk'}</Button>
      <p className={css.line}>{line}</p>
    </div>
  );
}
