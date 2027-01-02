import { IconCopy } from '@tabler/icons-react';
import { useState, type ReactNode } from 'react';
import { runAct } from '../act/runAct.tsx';
import { Button } from '../kit/Button.tsx';
import { QrCode } from '../kit/Lists.tsx';
import { groupCode } from '../lib/bytes.ts';
import { formatClock } from '../lib/format.ts';
import { useNow } from '../state/hooks.ts';
import { toast } from '../state/overlays.ts';
import type { Link } from '../types/link.ts';
import css from './pages.module.css';

const VALID_MS = 5 * 60_000;

/** A code that lets one more device in (`vpc.pair.code`), as letters and as a QR code, for five minutes. */
export function PairCode({ link, help }: { link: Link; help: ReactNode }) {
  const [code, setCode] = useState<{ text: string; until: number } | null>(null);
  const now = useNow(code !== null);
  const left = code ? (code.until - now) / 1000 : 0;
  const show = async () => {
    const answer = await runAct(link, 'vpc.pair.code') as { code: string; expires: number };
    const until = answer.expires * 1000;
    // A clock that is wrong on this device must not hide a code that is good.
    setCode({ text: groupCode(answer.code.replace(/[\s-]/g, '')), until: until > Date.now() && until < Date.now() + VALID_MS ? until : Date.now() + VALID_MS });
  };
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code!.text);          // some browsers have no clipboard at all
      toast('Code copied');
    } catch {
      toast('Copying is not allowed here. Select the code and copy it.', 'warn');
    }
  };
  if (!code || left <= 0) {
    return (
      <div className={css.before}>
        <p>{code ?'That code is over.' : help}</p>
        <Button kind="primary" wide onClick={show}>Show code</Button>
      </div>
    );
  }
  return (
    <div className={css.code}>
      <QrCode text={code.text.replaceAll(' ', '')} size={184} label="The code as a QR code" />
      <p className={css.letters}>{code.text}</p>
      <p className={css.hint}>Good for one device, {formatClock(left)} more</p>
      <Button kind="primary" wide icon={IconCopy} onClick={copy}>Copy</Button>
      <p>{help}</p>
    </div>
  );
}
