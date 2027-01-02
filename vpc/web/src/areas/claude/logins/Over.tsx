import { useState } from 'react';
import { Button, useAct, usePc, useSession } from '../../../core/index.ts';
import css from '../claude.module.css';
import { Output } from '../detail/Output.tsx';
import { useJobs, useShowsUp } from '../hooks/useClaude.ts';
import { setClaudeLogin } from '../lib/login.ts';
import { LOGIN_OVER, sessions, STOPPING } from '../lib/words.ts';
import type { ClaudeLogin } from '../types/claude.ts';
import own from './login.module.css';

const ENDS = { ok: 'Logged in.', failed: 'That did not work. Nothing was changed.', gone: LOGIN_OVER, pending: '' };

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
  const { state, actions } = useSession();
  const [asked, setAsked] = useState<number>();
  // The stop that was asked since this login, from here or from another device, also after he has looked elsewhere. Newest first.
  const job = useJobs().find(({ kind, started }) => kind === 'claude.stop_older' && started >= before);
  const waits = useShowsUp(asked, Boolean(job));
  if (job?.state === 'done') {
    // How many: the PC keeps that for its last three jobs only.
    const stopped = (job.rows?.[0] as { stopped?: number } | undefined)?.stopped;
    return (
      <p className={css.says} role="status">
        {stopped === undefined ? 'The old sessions have' : sessions(stopped)} stopped. Resume a chat from its project to go on with the new account.
      </p>
    );
  }
  if (job?.state === 'running' || waits) return <p className={css.says} role="status">{STOPPING}</p>;
  const stop = async () => { await act('claude.stop_older', { before }); setAsked(Date.now()); };
  return (
    <div className={own.old}>
      <p>{sessions(running)} still use{running === 1 ? 's' : ''} the old account.</p>
      {actions.has('claude.stop_older') && <Button kind="danger" disabled={state !== 'ready'} onClick={stop}>Stop {running === 1 ? 'it' : 'them'}</Button>}
    </div>
  );
}
