import { useEffect, useState } from 'react';
import { Button, ErrorState, holdPage, Loading, openOutside, useAct, usePc, useSession, type VpcError } from '../../../core/index.ts';
import { Silent } from '../../overview/Silent.tsx';
import css from '../claude.module.css';
import { Output } from '../detail/Output.tsx';
import type { useQuery } from '../hooks/useClaude.ts';
import { forgetGithubDone, setGithubAsked, setGithubLogin, useGithubAsked, useGithubLogin } from '../lib/login.ts';
import { asVpcError, copyText, useNow, useQuestion } from '../lib/reach.ts';
import { forEverybody, LOGIN_OVER } from '../lib/words.ts';
import type { Account, GithubAnswer, GithubLogin as Login } from '../types/claude.ts';
import own from './login.module.css';

const GOOD_FOR = 15 * 60_000;   // ms that GitHub takes a code
const PAUSE = 1000;             // the PC waits with each answer by itself; this only keeps a broken one from being asked without end
const LONG_PAUSE = 5000;
const AWAY = new Set(['offline', 'locked']);

const ENDS = { ok: '', pending: 'The code ran out.', gone: LOGIN_OVER, failed: 'That did not work.' };
const SHOWED = 'What GitHub\'s program showed';

/** Who is logged in to GitHub on this PC, and a new login by a code that he types on GitHub's own page. */
export function GithubLogin({ account: { data, error, reload } }: { account: ReturnType<typeof useQuery<Account>> }) {
  const pc = usePc();
  const act = useAct();
  const { state, actions } = useSession();
  const login = useGithubLogin(pc.name);
  const asked = useGithubAsked(pc.name);
  const question = useQuestion();
  const [failed, setFailed] = useState<VpcError | null>(null);
  const over = login?.step === 'over' ? login.answer : null;
  const who = over?.state === 'ok' ? over.user || 'your account' : data?.github;
  useEffect(() => () => forgetGithubDone(pc.name), [pc.name]);
  const begin = async () => {
    setFailed(null);
    setGithubAsked(pc.name, true);                  // outside of this page: he may look elsewhere meanwhile
    try {
      const { code, url } = await act('github.login');
      setGithubLogin(pc.name, { step: 'code', code, url, until: Date.now() + GOOD_FOR });
    } catch (reason) {
      const known = asVpcError(reason);
      if (known.code !== 'cancelled') setFailed(known);
    } finally {
      setGithubAsked(pc.name, false);
    }
  };
  return (
    <div className={css.scroll} data-old={state !== 'ready' || undefined}>
      {data && <div className={css.alone}><Silent /></div>}
      <header className={css.head}><div><h2>GitHub login</h2></div></header>
      {!data && (error ? <ErrorState error={error} onRetry={reload} /> : <Loading count={1} onRetry={reload} />)}
      {over && over.state !== 'ok' && <p className={css.says} role="status">{ENDS[over.state]}</p>}
      {/* With a code he logs in anew: that GitHub did not answer before says nothing about it. */}
      {data && !(who === null && login?.step === 'code') && (
        <p className={css.says} role={over?.state === 'ok' ? 'status' : undefined}>
          {who ? <>Logged in as <b>{who}</b></> : who === null ? 'GitHub did not answer.' : 'Nobody is logged in.'}
        </p>
      )}
      {pc.shared && <p className={css.quiet}>{forEverybody(pc.name)}</p>}
      {login?.step === 'code' ? <Waiting login={login} onOver={reload} /> : data && actions.has('github.login') && (
        <div className={css.buttons}>
          {who === null && <Button onClick={reload}>Ask again</Button>}
          {/* Until he answers the question, nothing is on its way. */}
          <Button kind={who ? 'soft' : 'primary'} busy={asked && !question} disabled={state !== 'ready'} onClick={begin}>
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

/**
 * Asks the PC again and again until the code is entered, refused, replaced or too old. Closed in between, it goes on where it was. That the
 * code ran out it says only after an answer of the PC: he may have entered it in time and come back later.
 */
function Waiting({ login: { code, url, until }, onOver }: { login: Extract<Login, { step: 'code' }>; onOver: () => void }) {
  const { name } = usePc();
  const act = useAct();
  const minutes = Math.ceil((until - useNow()) / 60_000);
  useEffect(() => holdPage(), []);                 // the one-time code is in memory only: a reload would lose it
  useEffect(() => {
    let left = false;
    const pause = (ms: number) => new Promise((done) => { setTimeout(done, ms); });
    const wait = async (): Promise<GithubAnswer | null> => {
      for (;;) {
        const late = Date.now() >= until;
        let answer: GithubAnswer | null = null;
        let away = false;                           // or locked, for a moment; the login waits there
        try { answer = await act('github.result', { code }, { quiet: true }); } catch (reason) { away = AWAY.has(asVpcError(reason).code); }
        if (left) return null;
        if (answer && answer.state !== 'pending') return answer;
        if (late && !away) return { state: 'pending', user: null, screen: '' };
        await pause(answer ? PAUSE : LONG_PAUSE);
        if (left) return null;
      }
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
      <p>
        {minutes > 0 ? `It runs out in ${minutes} minute${minutes === 1 ? '' : 's'}. This page changes when you have entered it.`
          : `It has run out. ${name} has not said yet whether you entered it in time.`}
      </p>
    </div>
  );
}
