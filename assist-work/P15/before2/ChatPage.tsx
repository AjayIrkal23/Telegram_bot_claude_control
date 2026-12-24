import { IconMessage } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Empty, formatTime, Screen, Segmented, useAct, usePc, useSession } from '../../../core/index.ts';
import css from './transfers.module.css';

const TIMES = ['5', '15', '60'] as const;

/** Files of this PC for the chat (`?view=chat-files`): his yes, for a short time. The question itself, the held button and the PIN come from the registry. */
export function ChatPage() {
  const pc = usePc();
  const act = useAct();
  const { actions, caps } = useSession();
  const [minutes, setMinutes] = useState<(typeof TIMES)[number]>('15');
  const [until, setUntil] = useState<number | null>(null);
  if (!actions.has('vpc.chat.files') || !caps.chat) return <Screen title="Files for the chat"><Empty icon={IconMessage} text={`${pc.name} has no bot, so its files cannot go into the chat.`} /></Screen>;
  const allow = async () => {
    const answer = await act('vpc.chat.files', { minutes: Number(minutes) }, { vars: { minutes } });
    setUntil(answer?.until ?? Date.now() / 1000 + Number(minutes) * 60);
  };
  return (
    <Screen title="Files for the chat">
      <div className={css.asks}>
        {until ? <p role="status">{`The chat may take files of ${pc.name} until ${formatTime(until)}.`}</p>
          : <p>{`Only after your yes here can the chat look through ${pc.name} and take files of it. Whoever has your Telegram open cannot do it alone.`}</p>}
        <Segmented label="For how long" value={minutes} onChange={setMinutes} options={TIMES.map((v) => ({ v, label: `${v} min` }))} />
        <Button kind="primary" wide onClick={allow}>{until ? `Allow it for ${minutes} minutes from now` : `Allow it for ${minutes} minutes`}</Button>
        <p className={css.says}>Telegram keeps a copy of what goes through the chat. Lock everything ends it at once.</p>
      </div>
    </Screen>
  );
}
