import { Button, ErrorState, formatAgo, Loading, Row, Section, useAct, useSession } from '../../../core/index.ts';
import css from '../claude.module.css';
import { useStart } from '../hooks/useStart.ts';
import { labelOf } from '../lib/words.ts';
import { None } from '../list/None.tsx';
import { Head } from './Head.tsx';
import { Output } from './Output.tsx';
import { Running } from './Running.tsx';
import { Waits } from './Waits.tsx';

/** One project: the session that runs in it, or a new one, or one of its past chats. "" is the home folder. */
export function ProjectView({ name }: { name: string }) {
  const label = labelOf(name);
  const act = useAct();
  const { state, actions } = useSession();
  const now = useStart(name, label);
  const { data, error, reload } = now.query;
  const off = state !== 'ready';
  if (!data && error?.code === 'not_found') return <div className={css.scroll}><ErrorState error={error} /></div>;
  const free = !now.starting && !now.alive;
  const again = Boolean(now.failed && now.tried);
  const ended = now.detail?.dead ? now.detail : null;
  return (
    <div className={css.scroll} data-old={off || undefined}>
      <Head label={data?.label ?? label} folder={data?.folder} />
      {now.starting && (
        <>
          <Waits text={`${now.chat ? 'Resuming a chat' : 'Starting Claude'} in ${label}…`} since={now.since} />
          <p className={css.quiet}>It goes on when you leave this page.</p>
          {now.detail && !now.detail.dead && <Output text={now.detail.tail} title="What Claude shows" />}
        </>
      )}
      {!now.starting && now.alive && (now.detail && !now.detail.dead
        ? <Running detail={now.detail} says={now.says} onLook={() => now.start(now.chat)} /> : <Loading shape="block" />)}
      {free && now.failed && <p className={css.says} role="status">{now.failed}</p>}
      {free && actions.has('claude.open') && (
        <div className={css.buttons}>
          {again && <Button kind="primary" disabled={off} onClick={() => now.start(now.chat)}>Try again</Button>}
          {(!again || now.chat) && <Button kind={again ? 'soft' : 'primary'} disabled={off || !now.known} onClick={() => now.start(null)}>New session</Button>}
          {ended && actions.has('claude.clear') && <Button disabled={off} onClick={() => act('claude.clear', { key: ended.key })}>Clear</Button>}
        </div>
      )}
      {free && now.failed && now.tail && <Output text={now.tail} title="What Claude showed" />}
      {free && (
        <Section title="Past chats">
          {!data && (error ? <ErrorState error={error} onRetry={reload} /> : <Loading onRetry={reload} />)}
          {data?.chats.length === 0 && <None text="No past chats here yet." />}
          {data?.chats.map((chat) => (
            <Row key={chat.id} title={<span className={css.chat} data-cut>{chat.title}</span>} value={formatAgo(chat.mtime)}
              onClick={off || !actions.has('claude.open') ? undefined : () => now.start(chat.id)} />
          ))}
        </Section>
      )}
    </div>
  );
}
