import { useEffect, useState } from 'react';
import { Button, holdPage, inTelegram, openOutside, toast, useAct, usePc, useSession } from '../../../core/index.ts';
import { Waits } from '../detail/Waits.tsx';
import { claudeLoginNow, isCode, setClaudeLogin } from '../lib/login.ts';
import { asVpcError, useQuestion } from '../lib/reach.ts';
import type { Account, ClaudeLogin, CodeAnswer } from '../types/claude.ts';
import { Field } from './Field.tsx';
import css from './login.module.css';

const LONGEST = 1100;           // `text` of claude.login_code
type Step = Extract<ClaudeLogin, { step: 'code' }>;

/** Whether this address is the account of the PC now; `claude.account` says "address (plan)". */
async function isNow(act: ReturnType<typeof useAct>, email: string): Promise<boolean> {
  const found: Account | null = await act('claude.account', {}, { quiet: true }).catch(() => null);
  return found?.claude?.split(' (')[0].toLowerCase() === email.toLowerCase();
}

/** The three steps on one page. The code stands in this field and goes to the PC, nowhere else. */
export function CodeSteps({ login, onOver }: { login: Step; onOver: () => void }) {
  const { email, url, since = 0, renewing = false } = login;
  const { name } = usePc();
  const act = useAct();
  const { state } = useSession();
  const [code, setCode] = useState('');
  const [wrong, setWrong] = useState('');
  const question = useQuestion();
  const getting = renewing && !question;           // until he answers it, no new page is on its way
  const held = Boolean(url) || since > 0;          // in memory only: the link, and what the PC says to the code
  useEffect(() => (held ? holdPage() : undefined), [held]);
  const write = (text: string) => { setCode(text); setWrong(''); };       // what was wrong is not what stands there now

  const send = async () => {
    const text = code.trim();
    if (since || renewing) return;
    setWrong(isCode(text) ? '' : 'That is not the code from the page.');
    if (!isCode(text)) return;
    setClaudeLogin(name, { step: 'code', email, url, since: Date.now() });      // outside of this page: he may look elsewhere meanwhile
    try {
      let answer: CodeAnswer = await act('claude.login_code', { text });
      if (answer.result === 'pending') {
        setWrong('Claude is still busy with it. Send the code again.');
        setClaudeLogin(name, { step: 'code', email, url });
        return;
      }
      // `gone` is also a login that has worked: Claude was called busy and then finished. The chat asks who is logged in, too.
      // No sessions to stop then: `at` is later than that login, and what began since would be stopped with the old ones.
      if (answer.result === 'gone' && await isNow(act, email)) answer = { ...answer, result: 'ok', running: 0 };
      setClaudeLogin(name, { step: 'over', email, answer });
      onOver();
    } catch {                               // said already; what he pasted stays for another try
      setClaudeLogin(name, { step: 'code', email, url });
    }
  };
  const again = async () => {
    const mine: Step = { step: 'code', email, url, renewing: true };
    setClaudeLogin(name, mine);
    const end = (next: ClaudeLogin) => { if (claudeLoginNow(name) === mine) setClaudeLogin(name, next); };      // else he has cancelled
    try {
      end({ step: 'code', email, url: (await act('claude.login', { email })).url });
    } catch (reason) {
      const { code: why, msg, extra } = asVpcError(reason);
      // The PC ended the login before it asked for this one: the page that he has opened is worth nothing now.
      end(why === 'failed' ? { step: 'email', email, failed: { msg, screen: extra.screen ?? '' } } : { step: 'code', email, url });
    }
  };

  return (
    <ol className={css.steps}>
      <li>
        {url ? (
          <>
            <p>Open the page of Claude, in a private tab if that browser has another account.</p>
            <div><Button kind="primary" onClick={() => openOutside(url)}>Open the sign-in page</Button></div>
          </>
        ) : (
          <>
            <p>{getting ? 'Getting the sign-in page…' : 'The sign-in page that you have opened is still good.'}</p>
            <div><Button busy={getting} disabled={state !== 'ready' || since > 0} onClick={again}>Get a new page</Button></div>
          </>
        )}
      </li>
      <li><p>Log in as <b>{email}</b> with the code that Claude mails you, then tap Authorize.</p></li>
      <li>
        <Field label="Enter the code that the page shows" value={code} onChange={write} onSend={() => void send()} wrong={wrong} mono maxLength={LONGEST}>
          {/* once the code is on its way there is nothing to take back */}
          <Button disabled={since > 0} onClick={() => setClaudeLogin(name, null)}>Cancel</Button>
          <Paste onText={write} disabled={since > 0} />
          <Button submit kind={url ? 'soft' : 'primary'} busy={since > 0} disabled={!code.trim() || state !== 'ready' || renewing}>Log in</Button>
        </Field>
        {since > 0 && <Waits text="Checking the code…" since={since} />}
      </li>
    </ol>
  );
}

/** Only where the browser hands out its clipboard: Telegram's window does not. */
function Paste({ onText, disabled }: { onText: (text: string) => void; disabled: boolean }) {
  if (inTelegram || !navigator.clipboard?.readText) return null;
  const paste = async () => {
    const text = (await navigator.clipboard.readText().catch(() => '')).trim().slice(0, LONGEST);
    if (text) onText(text);
    else toast('Paste the code into the field.', 'warn');          // not allowed, or a picture, or nothing
  };
  return <Button disabled={disabled} onClick={paste}>Paste</Button>;
}
