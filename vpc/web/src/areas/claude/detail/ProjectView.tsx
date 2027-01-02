import { Button, ErrorState, formatAgo, Row, Section, useSession } from '../../../core/index.ts';
import { Silent } from '../../overview/Silent.tsx';
import { Unread } from '../../overview/Unread.tsx';
import css from '../claude.module.css';
import { useClear } from '../hooks/useClaude.ts';
import { useStart } from '../hooks/useStart.ts';
import { labelOf } from '../lib/words.ts';
import { None } from '../list/None.tsx';
import { Head } from './Head.tsx';
import { Output } from './Output.tsx';
import { Running } from './Running.tsx';
import { Waits } from './Waits.tsx';

/** One project: the session that runs in it, or a new one, or one of its past chats. "" is the home folder. `names`: all projects of this PC, once they are known. */
export function ProjectView({ name, names }: { name: string; names?: string[] }) {
  const label = labelOf(name);
  const clear = useClear();
  const { state, actions } = useSession();
  const alone = Boolean(names) && !['', ...names!].some((other) => other !== name && labelOf(other) === label);
  const now = useStart(name, label, alone);
  const { data, error, reload } = now.query;
  const off = state !== 'ready';
  if (!data && error?.code === 'not_found') return <div className={css.scroll}><ErrorState error={error} /></div>;
  const free = !now.starting && !now.alive && !now.unsure;
  const again = Boolean(now.failed && now.tried);
  const ended = now.detail?.dead ? now.detail : null;
  return (
    <div className={css.scroll} data-old={off || undefined}>
      {data && <div className={css.alone}><Silent /></div>}
      <Head label={data?.label ?? label} folder={data?.folder} />
      {now.starting && (
        <>
          <Waits text={`${now.chat ? 'Resuming a chat' : 'Starting Claude'} in ${label}…`} since={now.since} />
          <p className={css.quiet}>It goes on when you leave this page.</p>
          {now.detail && !now.detail.dead && <Output text={now.detail.tail} title="What Claude shows" />}
        </>
      )}
      {!now.starting && now.alive && (now.detail && !now.detail.dead
        ? <Running detail={now.detail} says={now.says} onLook={() => now.start(now.chat)} looking={now.looking} />
        : <Unread error={now.unread} again={now.read} shape="block" />)}
      {!now.starting && now.unsure && <Unread error={error} again={reload} shape="block" />}
      {free && now.unlisted && <Section><Unread error={now.unlisted} again={now.list} part /></Section>}
      {free && now.failed && <p className={css.says} role="status">{now.failed}</p>}
      {free && actions.has('claude.open') && (
        <div className={css.buttons}>
          {again && <Button kind="primary" disabled={off} onClick={() => now.start(now.chat)}>Try again</Button>}
          {(!again || now.chat) && <Button kind={again ? 'soft' : 'primary'} disabled={off || !now.known} onClick={() => now.start(null)}>New session</Button>}
          {ended && actions.has('claude.clear') && <Button disabled={off} onClick={() => clear(ended.key)}>Clear</Button>}
        </div>
      )}
      {free && now.failed && now.tail && <Output text={now.tail} title="What Claude showed" />}
      {free && (
        <Section title="Past chats">
          {!data && <Unread error={error} again={reload} />}
          {data?.chats.length === 0 && <None text="No past chats here yet." />}
          {data?.chats.map((chat) => (
            <Row key={chat.id} title={<span className={css.chat} data-cut>{chat.title}</span>} value={formatAgo(chat.mtime)}
              onClick={off || now.unlisted || !actions.has('claude.open') ? undefined : () => now.start(chat.id)} />
          ))}
        </Section>
      )}
    </div>
  );
}
