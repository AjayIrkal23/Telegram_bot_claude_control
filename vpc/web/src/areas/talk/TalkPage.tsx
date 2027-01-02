import { Button, inTelegram, openOutside, Row, Screen, SliderRow, url, useLink, useLinkState, usePc, useTopic } from '../../core/index.ts';
import { tryNow } from '../../core/pages/Away.tsx';
import { NoAnswer } from '../overview/Unread.tsx';
import { useNever } from '../overview/useNever.ts';
import { end, mute, useTalk, volume } from './conversation.ts';
import css from './talk.module.css';
import { TalkButton } from './TalkButton.tsx';
import type { TalkState, TalkTopic } from './types.ts';
import { useClock } from './useClock.ts';
import { overText, statusText, stillThere } from './words.ts';

/** The page "Talk". Opening it starts nothing: the conversation starts with a tap on the button. */
export function TalkPage() {
  const pc = usePc();
  const talk = useTalk();
  const mine = talk?.pc === pc.name ? talk : null;
  return <Screen title="Talk">{mine && mine.step !== 'over' ? <Running talk={mine} /> : <Over talk={mine} />}</Screen>;
}

/** No conversation runs: why the last one ended, and the button. A try that never opened the line was no conversation. */
function Over({ talk }: { talk: TalkState | null }) {
  const pc = usePc();
  const link = useLink();
  const { state } = useLinkState();
  const never = useNever();
  const began = talk !== null && talk.since !== null;
  const says = talk?.over && overText(talk.over, pc.name, began);
  const browser = () => openOutside(url(pc.name, `/?pc=${encodeURIComponent(pc.name)}&view=overview`));
  // Whether this PC can talk at all is not known then, so the button would not stand there.
  if (never && !says) return <NoAnswer />;
  return (
    <div className={css.page}>
      {says && <p role="status" className={css.state}>{says}</p>}
      {talk?.over === 'refused' && inTelegram && <Button wide onClick={browser}>Open in the browser</Button>}
      <TalkButton again={began} />
      {link && state === 'offline' && <Button wide onClick={() => tryNow(link)}>Try now</Button>}
    </div>
  );
}

function Running({ talk }: { talk: TalkState }) {
  const pc = usePc();
  const { data } = useTopic<TalkTopic>('talk');
  const time = useClock(talk.since);
  return (
    <div className={css.page}>
      <Row title={pc.name} value={time ?? undefined} />
      <p role="status" className={css.state}>{statusText(talk, pc.name)}</p>
      {talk.weak && <p className={css.warn}>The line is weak. Words may get lost.</p>}
      {talk.idle && <p role="alert" className={css.warn}>{stillThere()}</p>}
      <div className={css.actions}>
        <Button pressed={talk.muted} onClick={() => mute(!talk.muted)}>Mute my microphone</Button>
        <Button onClick={end}>End</Button>
      </div>
      {talk.volume !== null && (
        <SliderRow label="Volume in the room" value={Math.round(talk.volume * 100)} min={40} max={100} live
          format={(value) => `${value} %`} onChange={(value) => volume(value / 100)} />
      )}
      {/* Below the word, not beside it: a long name would be cut there, and nothing would show the rest. */}
      {data?.mic && <Row title="Microphone" note={data.mic.name} />}
      {data?.speaker && <Row title="Speaker" note={data.speaker.name} />}
      {talk.step === 'open' && talk.room === 'on' && <p className={css.note}>A tone was played, and a notice on the screen says that you can hear the room.</p>}
    </div>
  );
}
