import { useEffect, useState } from 'react';
import { Button, ErrorState, Loading, toast, useAct, usePc, useSession, type PcName } from '../../../core/index.ts';
import { Silent } from '../../overview/Silent.tsx';
import css from '../claude.module.css';
import { Output } from '../detail/Output.tsx';
import { Waits } from '../detail/Waits.tsx';
import type { useQuery } from '../hooks/useClaude.ts';
import { claudeLoginNow, isEmail, setClaudeLogin, useClaudeLogin } from '../lib/login.ts';
import { asVpcError, useQuestion } from '../lib/reach.ts';
import { forEverybody } from '../lib/words.ts';
import type { Account, ClaudeLogin as Login } from '../types/claude.ts';
import { CodeSteps } from './CodeSteps.tsx';
import { Field } from './Field.tsx';
import own from './login.module.css';
import { Over } from './Over.tsx';

/** Who is logged in to Claude on this PC, and the way to another account. The present login holds until the new one works. */
export function ClaudeLogin({ account: { data, error, reload } }: { account: ReturnType<typeof useQuery<Account>> }) {
  const pc = usePc();
  const { state, actions } = useSession();
  const login = useClaudeLogin(pc.name);
  return (
    <div className={css.scroll} data-old={state !== 'ready' || undefined}>
      {data && <div className={css.alone}><Silent /></div>}
      <header className={css.head}><div><h2>Claude login</h2></div></header>
      {!data && (error ? <ErrorState error={error} onRetry={reload} /> : <Loading count={1} onRetry={reload} />)}
      {data && <p className={css.says}>{data.claude ? <>Logged in as <b>{data.claude}</b></> : 'Nobody is logged in.'}</p>}
      {pc.shared && <p className={css.quiet}>{forEverybody(pc.name)}</p>}
      {!login && data && actions.has('claude.login') && (
        <div className={css.buttons}>
          <Button kind={data.claude ? 'soft' : 'primary'} disabled={state !== 'ready'} onClick={() => setClaudeLogin(pc.name, { step: 'email', email: '' })}>
            {data.claude ? 'Another account' : 'Log in'}
          </Button>
        </div>
      )}
      {login?.step === 'email' && <EmailStep login={login} />}
      {login?.step === 'code' && <CodeSteps key={login.email} login={login} onOver={reload} />}
      {login?.step === 'over' && <Over login={login} />}
    </div>
  );
}

/** The PCs whose step for the address is on view. */
const onView = new Set<PcName>();

/** The address, and then Claude's own page for it, which may take half a minute. It goes on while he looks at another page. */
function EmailStep({ login: { email: before, since = 0, failed } }: { login: Extract<Login, { step: 'email' }> }) {
  const { name } = usePc();
  const act = useAct();
  const { state } = useSession();
  const [email, setEmail] = useState(before);
  const [wrong, setWrong] = useState('');
  const question = useQuestion();
  const getting = since > 0 && !question;             // until he answers it, nothing is on its way
  useEffect(() => { onView.add(name); return () => { onView.delete(name); }; }, [name]);
  const send = async () => {
    const address = email.trim();
    if (since) return;
    setWrong(isEmail(address) ? '' : 'That is not an email address.');
    if (!isEmail(address)) return;
    const step = { step: 'email' as const, email: address };
    const at = Date.now();
    setClaudeLogin(name, { ...step, since: at });
    const stillWaits = () => { const now = claudeLoginNow(name); return now?.step === 'email' && now.since === at; };
    try {
      const { url } = await act('claude.login', { email: address }, { ownError: true });
      if (stillWaits()) setClaudeLogin(name, { step: 'code', email: address, url });
    } catch (reason) {
      const { code, msg, extra } = asVpcError(reason);
      if (!stillWaits()) return;
      setClaudeLogin(name, code === 'cancelled' ? step : { ...step, failed: { msg, screen: extra.screen ?? '' } });
      // The step says it itself; who has left it hears it from the short message.
      if (code !== 'cancelled' && !onView.has(name)) toast(msg || `${name} could not do that.`, 'warn', name);
    }
  };
  return (
    <>
      <Field label="Email of the account" type="email" value={email} onChange={(text) => { setEmail(text); setWrong(''); }} onSend={() => void send()} wrong={wrong} maxLength={200}>
        <Button onClick={() => setClaudeLogin(name, null)}>Cancel</Button>
        <Button submit kind="primary" busy={getting} disabled={!email.trim() || state !== 'ready'}>Next</Button>
      </Field>
      {getting && <Waits text="Getting the sign-in page…" since={since} />}
      {failed && <p className={own.wrong} role="alert">{failed.msg}</p>}
      {failed?.screen && <Output text={failed.screen} title="What Claude showed" />}
    </>
  );
}
