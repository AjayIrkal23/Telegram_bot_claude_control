import { useState } from 'react';
import { Button, inTelegram, openOutside, toast, useAct, usePc, useSession } from '../../../core/index.ts';
import { Waits } from '../detail/Waits.tsx';
import { isCode, setClaudeLogin } from '../lib/login.ts';
import type { ClaudeLogin, CodeAnswer } from '../types/claude.ts';
import { Field } from './Field.tsx';
import css from './login.module.css';

const LONGEST = 1100;           // `text` of claude.login_code

/** The three steps on one page. The code stands in this field and goes to the PC, nowhere else. */
export function CodeSteps({ login: { email, url }, onOver }: { login: Extract<ClaudeLogin, { step: 'code' }>; onOver: () => void }) {
  const { name } = usePc();
  const act = useAct();
  const { state } = useSession();
  const [code, setCode] = useState('');
  const [wrong, setWrong] = useState('');
  const [since, setSince] = useState(0);

  const send = async () => {
    const text = code.trim();
    if (since) return;
    setWrong(isCode(text) ? '' : 'That is not the code from the page.');
    if (!isCode(text)) return;
    setSince(Date.now());
    try {
      const answer: CodeAnswer = await act('claude.login_code', { text });
      if (answer.result === 'pending') {
        setWrong('Claude is still busy with it. Send the code again.');
        setSince(0);
        return;
      }
      setClaudeLogin(name, { step: 'over', email, answer });
      onOver();
    } catch {                               // said already; what he pasted stays for another try
      setSince(0);
    }
  };
  const again = async () => {
    const answer = await act('claude.login', { email });
    setClaudeLogin(name, { step: 'code', email, url: answer.url });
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
            <p>The sign-in page that you have opened is still good.</p>
            <div><Button disabled={state !== 'ready' || since > 0} onClick={again}>Get a new page</Button></div>
          </>
        )}
      </li>
      <li><p>Log in as <b>{email}</b> with the code that Claude mails you, then tap Authorize.</p></li>
      <li>
        <Field label="Enter the code that the page shows" value={code} onChange={setCode} onSend={() => void send()} wrong={wrong} mono maxLength={LONGEST}>
          <Button onClick={() => setClaudeLogin(name, null)}>Cancel</Button>
          <Paste onText={setCode} />
          <Button submit kind={url ? 'soft' : 'primary'} busy={since > 0} disabled={!code.trim() || state !== 'ready'}>Log in</Button>
        </Field>
        {since > 0 && <Waits text="Checking the code…" since={since} />}
      </li>
    </ol>
  );
}

/** Only where the browser hands out its clipboard: Telegram's window does not. */
function Paste({ onText }: { onText: (text: string) => void }) {
  if (inTelegram || !navigator.clipboard?.readText) return null;
  const paste = () => navigator.clipboard.readText().then((text) => onText(text.trim().slice(0, LONGEST)), () => toast('Paste the code into the field.', 'warn'));
  return <Button onClick={paste}>Paste</Button>;
}
