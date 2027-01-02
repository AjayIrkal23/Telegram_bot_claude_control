import { useState } from 'react';
import { Button, Empty, formatTime, Loading, requestUnlock, Row, Screen, Section, Segmented, toast, Toggle, useAct, useLink, usePc, useSession, useSystem } from '../../../core/index.ts';
import { NoAnswer } from '../../overview/Unread.tsx';
import { usePlaces } from '../hooks/usePlaces.ts';
import { shortPath } from '../lib/words.ts';
import { useChatYes } from './hooks/useChatYes.ts';
import { VpcError } from './lib/core.ts';
import css from './transfers.module.css';

const TIMES = ['5', '15', '60'] as const;
const TITLE = 'Files for the chat';

/** Files of this PC for the chat (`?view=chat-files`): his yes, for a short time, and its end. The question itself, the held button and the PIN come from the registry. */
export function ChatPage() {
  const pc = usePc();
  const act = useAct();
  const link = useLink();
  const { actions, caps, state, unlocked } = useSession();
  const { until, silent, folders, say } = useChatYes();
  const [minutes, setMinutes] = useState<(typeof TIMES)[number]>('15');
  if (state === 'connecting') return <Screen title={TITLE}><Loading /></Screen>;
  if (!link || (state !== 'ready' && state !== 'locked')) return <Screen title={TITLE}><NoAnswer note="Whether the chat may take its files now is not known." /></Screen>;
  if (!actions.has('vpc.chat.files') || !caps.chat) return <Screen title={TITLE}><Empty text={`${pc.name} has no bot`} note="So its files cannot go into the chat." /></Screen>;
  const allow = async () => say({ silent: false, until: (await act('vpc.chat.files', { minutes: Number(minutes) }, { vars: { minutes } })).until });
  // Not through `act`, which would ask a locked browser for the PIN first: this only takes something away.
  const end = async () => {
    try { await link.root('vpc.chat.close', {}); } catch (error) {
      toast(`It did not end. ${error instanceof VpcError ? error.msg : ''}`.trim(), 'warn', pc.name);
      return;
    }
    say({ silent: false, until: null });
    toast('The chat takes no more files.', 'info', pc.name);
  };
  const says = until ? `The chat may take files of ${pc.name} until ${formatTime(until)}.`
    : until === null ? `The chat takes no files of ${pc.name}. Only after your yes here can it look through them and take some. Whoever has your Telegram open cannot do it alone.`
      : !unlocked ? `${pc.name} is locked. After the unlock it says whether the chat may take its files now.`
        : silent || !actions.has('chat.files') ? `${pc.name} does not say whether the chat may take its files now.` : '';
  return (
    <Screen title={TITLE}>
      <div className={css.asks}>
        <p role="status">{says}</p>
        {/* Also when nobody knows whether there is anything to end. */}
        {until !== null && actions.has('vpc.chat.close') && <Button kind={until ? 'primary' : 'soft'} wide onClick={end}>End it now</Button>}
        {unlocked ? (
          <>
            <Segmented label="For how long" value={minutes} onChange={setMinutes} options={TIMES.map((v) => ({ v, label: `${v} min` }))} />
            <Button kind={until ? 'soft' : 'primary'} wide onClick={allow}>{until ? `Allow it for ${minutes} minutes from now` : `Allow it for ${minutes} minutes`}</Button>
            <p className={css.says}>Telegram keeps a copy of what goes through the chat. Lock everything ends it at once, and so does a restart of the PC.</p>
            {actions.has('chat.folder') && <ChatFolders folders={folders} onSay={(now) => say({ folders: now })} />}
          </>
        ) : <Button kind="primary" wide onClick={() => requestUnlock(link)}>{`Unlock ${pc.name}`}</Button>}
      </div>
    </Screen>
  );
}

/** The other direction: where files go that he sends to the bot. This stays until he takes it back. */
function ChatFolders({ folders, onSay }: { folders: string[]; onSay: (folders: string[]) => void }) {
  const pc = usePc();
  const act = useAct();
  const words = useSystem();
  const { home, setChat } = usePlaces();
  // One that he has switched off stays on view until he leaves, so that he can switch it on again.
  const [off, setOff] = useState<string[]>([]);
  const rows = [...folders, ...off.filter((path) => !folders.includes(path))].sort();
  const change = async (path: string, on: boolean) => {
    const now: string[] = (await act('chat.folder', { path, on }, { vars: { name: words.path.name(path) } })).folders;
    setOff((old) => [...old.filter((one) => one !== path), ...(on ? [] : [path])]);
    onSay(now);
    setChat(now);
  };
  return (
    <Section title={`Files from the chat to ${pc.name}`} note={`They go into "From Telegram"${rows.length ? ' or a folder above' : ''}. You allow another one with the three dots in that folder.`}>
      {rows.map((path) => (
        <Row key={path} title={words.path.name(path)} note={shortPath(path, home, words)}
          end={<Toggle label={`The chat may save in ${words.path.name(path)}`} checked={folders.includes(path)} onChange={(on) => change(path, on)} />} />
      ))}
    </Section>
  );
}
