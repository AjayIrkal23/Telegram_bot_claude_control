import { useEffect, useState } from 'react';
import { Button, ErrorState, Loading, openOutside, useAct, usePc, useSession, type VpcError } from '../../../core/index.ts';
import css from '../claude.module.css';
import { Output } from '../detail/Output.tsx';
import type { useQuery } from '../hooks/useClaude.ts';
import { setGithubLogin, useGithubLogin } from '../lib/login.ts';
import { asVpcError, copyText, useNow } from '../lib/reach.ts';
import { forEverybody } from '../lib/words.ts';
import type { Account, GithubAnswer, GithubLogin as Login } from '../types/claude.ts';
import own from './login.module.css';

const GOOD_FOR = 15 * 60_000;   // ms that GitHub takes a code
const PAUSE = 1000;             // the PC waits with each answer by itself; this only keeps a broken one from being asked without end
const LONG_PAUSE = 5000;

const ENDS = { ok: '', pending: 'The code ran out.', gone: 'Another login took its place.', failed: 'That did not work.' };
const SHOWED = 'What GitHub\'s program showed';

/** Who is logged in to GitHub on this PC, and a new login by a code that he types on GitHub's own page. */
export function GithubLogin({ account: { data, error, reload } }: { account: ReturnType<typeof useQuery<Account>> }) {
  const pc = usePc();
  const act = useAct();
  const { state, actions } = useSession();
  const login = useGithubLogin(pc.name);
  const [failed, setFailed] = useState<VpcError | null>(null);
  const over = login?.step === 'over' ? login.answer : null;
  const who = over?.state === 'ok' ? over.user || 'your account' : data?.github;
  const begin = async () => {
    setFailed(null);
    try {
      const { code, url } = await act('github.login');
      setGithubLogin(pc.name, { step: 'code', code, url, until: Date.now() + GOOD_FOR });
    } catch (reason) {
      const known = asVpcError(reason);
      if (known.code !== 'cancelled') setFailed(known);
    }
  };
  return (
    <div className={css.scroll} data-old={state !== 'ready' || undefined}>
      <header className={css.head}><div><h2>GitHub login</h2></div></header>
      {!data && (error ? <ErrorState error={error} onRetry={reload} /> : <Loading count={1} onRetry={reload} />)}
      {over && over.state !== 'ok' && <p className={css.says} role="status">{ENDS[over.state]}</p>}
      {data && (
        <p className={css.says} role={over?.state === 'ok' ? 'status' : undefined}>
          {who ? <>Logged in as <b>{who}</b></> : who === null ? 'GitHub did not answer.' : 'Nobody is logged in.'}
        </p>
      )}
      {pc.shared && <p className={css.quiet}>{forEverybody(pc.name)}</p>}
      {login?.step === 'code' ? <Waiting login={login} onOver={reload} /> : data && actions.has('github.login') && (
        <div className={css.buttons}>
          {who === null && <Button onClick={reload}>Ask again</Button>}
          <Button kind={who ? 'soft' : 'primary'} disabled={state !== 'ready'} onClick={begin}>
            {over && over.state !== 'ok' ? 'New code' : who ? 'Log in anew' : 'Log in'}
          </Button>
        </div>
      )}
      {failed && <p className={own.wrong} role="alert">{failed.msg}</p>}
      {failed?.extra.screen && <Output text={failed.extra.screen} title={SHOWED} />}
      {over?.state === 'failed' && <Output text={over.screen} title={SHOWED} />}
    </div>
  );
}

/** Asks the PC again and again until the code is entered, refused, replaced or too old. Closed in between, it goes on where it was. */
function Waiting({ login: { code, url, until }, onOver }: { login: Extract<Login, { step: 'code' }>; onOver: () => void }) {
  const { name } = usePc();
  const act = useAct();
  const minutes = Math.max(1, Math.ceil((until - useNow()) / 60_000));
  useEffect(() => {
    let left = false;
    const pause = (ms: number) => new Promise((done) => { setTimeout(done, ms); });
    const wait = async (): Promise<GithubAnswer | null> => {
      while (Date.now() < until) {
        let answer: GithubAnswer | null = null;
        try { answer = await act('github.result', { code }, { quiet: true }); } catch { /* the PC is away for a moment; the login waits there */ }
        if (left) return null;
        if (answer && answer.state !== 'pending') return answer;
        await pause(answer ? PAUSE : LONG_PAUSE);
        if (left) return null;
      }
      return { state: 'pending', user: null, screen: '' };
    };
    void wait().then((answer) => {
      if (!answer) return;
      setGithubLogin(name, { step: 'over', answer });
      onOver();
    });
    return () => { left = true; };
  }, [act, name, code, until, onOver]);
  return (
    <div className={own.oneTime}>
      <p>Enter this code on GitHub, on any device:</p>
      <p className={own.code}>{code}</p>
      <div className={css.buttons}>
        <Button onClick={() => copyText(code, 'Code copied.')}>Copy</Button>
        <Button kind="primary" onClick={() => openOutside(url)}>Open GitHub</Button>
      </div>
      <p>It runs out in {minutes} minute{minutes === 1 ? '' : 's'}. This page changes when you have entered it.</p>
    </div>
  );
}
