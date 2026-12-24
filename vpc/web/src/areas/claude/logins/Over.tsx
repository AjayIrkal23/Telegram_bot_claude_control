import { useState } from 'react';
import { Button, useAct, usePc, useSession } from '../../../core/index.ts';
import css from '../claude.module.css';
import { Output } from '../detail/Output.tsx';
import { useJobs } from '../hooks/useClaude.ts';
import { setClaudeLogin } from '../lib/login.ts';
import { sessions, STOPPING } from '../lib/words.ts';
import type { ClaudeLogin } from '../types/claude.ts';
import own from './login.module.css';

const ENDS = { ok: 'Logged in.', failed: 'That did not work. Nothing was changed.', gone: 'Another login took its place.', pending: '' };

/** How a Claude login ended. After a good one, the sessions that began before it still belong to the old account. */
export function Over({ login: { email, answer } }: { login: Extract<ClaudeLogin, { step: 'over' }> }) {
  const { name } = usePc();
  const { state } = useSession();
  const ok = answer.result === 'ok';
  return (
    <>
      <p className={css.says} role="status">{ENDS[answer.result]}</p>
      {ok && answer.running > 0 && <OldSessions running={answer.running} before={answer.at} />}
      <div className={css.buttons}>
        {ok ? <Button onClick={() => setClaudeLogin(name, null)}>Done</Button>
          : <Button kind="primary" disabled={state !== 'ready'} onClick={() => setClaudeLogin(name, { step: 'email', email })}>Start again</Button>}
        {!ok && <Button onClick={() => setClaudeLogin(name, null)}>Cancel</Button>}
      </div>
      {answer.result === 'failed' && <Output text={answer.screen} title="What Claude showed" />}
    </>
  );
}

function OldSessions({ running, before }: { running: number; before: number }) {
  const act = useAct();
  const { state } = useSession();
  const [asked, setAsked] = useState<string | null>(null);
  const job = useJobs().find(({ id, kind, state: stands }) => (asked ? id === asked : kind === 'claude.stop_older' && stands === 'running'));
  const stopped = (job?.rows?.[0] as { stopped?: number } | undefined)?.stopped;
  if (job?.state === 'done' && stopped !== undefined) {
    return <p className={css.says} role="status">{sessions(stopped)} stopped. Resume a chat from its project to go on with the new account.</p>;
  }
  if (job?.state === 'running' || (asked && !job)) return <p className={css.says} role="status">{STOPPING}</p>;
  const stop = async () => setAsked((await act('claude.stop_older', { before })).job);
  return (
    <div className={own.old}>
      <p>{sessions(running)} still use{running === 1 ? 's' : ''} the old account.</p>
      <Button kind="danger" disabled={state !== 'ready'} onClick={stop}>Stop {running === 1 ? 'it' : 'them'}</Button>
    </div>
  );
}
