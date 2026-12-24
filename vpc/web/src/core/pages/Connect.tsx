import { IconChevronLeft, IconClipboard, IconQrcode } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { Button } from '../kit/Button.tsx';
import { Logo } from '../kit/Logo.tsx';
import { PcBadge, PcScope } from '../kit/PcBadge.tsx';
import { cleanCode, CODE_LENGTH, groupCode } from '../lib/bytes.ts';
import { APP_NAME } from '../name.ts';
import { asVpcError } from '../net/error.ts';
import { findLink, getConfig, getLinks, hasOwnPage } from '../state/app.ts';
import { useLinkState } from '../state/hooks.ts';
import { back, currentPath, replace } from '../state/nav.ts';
import { toast } from '../state/overlays.ts';
import { useSystem } from '../system.ts';
import { haptic } from '../telegram/haptic.ts';
import { at, deviceName, inTelegram, isPhone, openChat, tg } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import { ByNumber } from './ByNumber.tsx';
import css from './connect.module.css';

/** What stands in the way, and the next step, for each refusal of a PC (contracts 5.1). */
const REFUSED: Record<string, { text: (pc: string) => string; step: 'code' | 'reopen' | 'again' }> = {
  unknown_device: { text: (pc) => `${pc} does not know this device any more.`, step: 'code' },
  revoked: { text: (pc) => `This device was removed from ${pc}.`, step: 'code' },
  bad_signature: { text: (pc) => `${pc} does not accept the key of this device.`, step: 'code' },
  key_changed: {
    text: (pc) => `${pc} shows another key than before. If ${APP_NAME} was installed anew there, connect again. If not, somebody may be in between: do not type your PIN.`,
    step: 'code',
  },
  bad_init_data: { text: () => 'Telegram\'s sign-in is too old. Close and open the app again.', step: 'reopen' },
  not_owner: { text: (pc) => `${pc} belongs to another Telegram account.`, step: 'reopen' },
  door_closed: { text: (pc) => `${pc} lets no browser in now. Switch the browser door on in the app inside Telegram.`, step: 'again' },
  locked_out: { text: (pc) => `Too many wrong PINs. ${pc} lets this device wait.`, step: 'again' },
};

/** A PC that this device is not connected to: one sentence and the one next step. */
export function ConnectPage({ pc }: { pc: Pc }) {
  const link = findLink(pc.name);
  const state = useLinkState(pc.name);
  const connected = state.state !== 'unpaired' && state.ready !== null;
  useEffect(() => { if (connected && currentPath()[1] === 'connect') replace([]); }, [connected]);
  const refused = state.refusal ? REFUSED[state.refusal.code] ?? { text: () => state.refusal!.msg || `${pc.name} does not let this device in.`, step: 'code' as const } : null;
  const step = refused?.step ?? 'code';
  return (
    <PcScope pc={pc} className={css.page}>
      {currentPath().length > 0 && !inTelegram && <div className={css.back}><Button kind="plain" icon={IconChevronLeft} label="Back" onClick={back} /></div>}
      <div className={css.box}>
        <div className={css.head}>
          <p className={css.app}><Logo />{APP_NAME}</p>
          <PcBadge size={48} />
          <h1>{step === 'code' ? `Connect this ${isPhone ? 'phone' : inTelegram ? 'Telegram' : 'browser'} to ${pc.name}` : pc.name}</h1>
          {refused && <p role="alert">{refused.text(pc.name)}</p>}
        </div>
        {!link ? <p>This page does not reach {pc.name}.</p>
          : state.number ? <ByNumber link={link} ask={state.number} />
            : step === 'code' ? <ByCode link={link} />
              : step === 'reopen' ? <Button kind="primary" wide onClick={() => openChat(getConfig().bot)}>Close the app</Button>
                : <Button kind="primary" wide onClick={() => link.retry()}>Try again</Button>}
        {getLinks().length > 1 && currentPath().length === 0 && <Other pc={pc} />}
      </div>
    </PcScope>
  );
}

/** With nothing connected yet, the other PC can come first too. */
function Other({ pc }: { pc: Pc }) {
  const other = getLinks().find((link) => link.pc.name !== pc.name)!.pc;
  return <PcScope pc={other} className={css.other}><Button kind="plain" onClick={() => replace([other.name, 'connect'])}>Connect {other.name} first</Button></PcScope>;
}

const scanFor = (text: string): string | null => {
  const code = cleanCode(text);
  return code.length === CODE_LENGTH ? code : null;
};

function ByCode({ link }: { link: Link }) {
  const { pc } = link;
  const system = useSystem(pc.name);
  const [code, setCode] = useState('');
  const [says, setSays] = useState<string | null>(null);
  const [number, setNumber] = useState(false);
  const scans = isPhone && at('6.4');
  const ownPage = getConfig().pc === pc.name && hasOwnPage(pc);
  const connect = async (text: string) => {
    setSays(null);
    try {
      await link.pair(text, ownPage ? `${deviceName()} (${pc.name}'s page)` : deviceName());
      haptic('success');
      toast(`Connected to ${pc.name}`, 'info', pc.name);
    } catch (error) {
      haptic('error');
      const { code: reason, msg } = asVpcError(error);
      setSays(reason === 'offline' || reason === 'timeout' ? `${pc.name} does not answer. Is it on?` : wrongCode(msg));
    }
  };
  const scan = () => tg!.showScanQrPopup({ text: `The code of ${pc.name}` }, (text) => {
    const found = scanFor(text);
    if (!found) return false;
    setCode(groupCode(found));
    void connect(found);
    return true;
  });
  if (number) return <ByNumber link={link} ask={null} onBack={() => setNumber(false)} />;
  return (
    <>
      <p className={css.how}>On {pc.name} run <code>{system.pair}</code>, or ask for the pairing code in a Claude session.</p>
      <form className={css.form} onSubmit={(event) => { event.preventDefault(); return connect(code); }}>
        <textarea value={code} rows={2} aria-label="Pairing code" placeholder="Paste the code" autoComplete="off" autoCapitalize="characters" autoCorrect="off"
          spellCheck={false} onChange={(event) => setCode(groupCode(cleanCode(event.target.value).slice(0, CODE_LENGTH)))}
          onKeyDown={(event) => { if (event.key === 'Enter') { event.preventDefault(); if (scanFor(code)) void connect(code); } }} />
        {says && <p className={css.error} role="alert">{says}</p>}
        <div className={css.buttons}>
          {scans ? <Button icon={IconQrcode} onClick={scan}>Scan QR</Button> : <Paste onText={(text) => setCode(groupCode(cleanCode(text).slice(0, CODE_LENGTH)))} />}
          <Button kind="primary" disabled={!scanFor(code)} onClick={() => connect(code)}>Connect</Button>
        </div>
      </form>
      {!inTelegram && <Button kind="plain" onClick={() => setNumber(true)}>No code at hand? Connect by number</Button>}
    </>
  );
}

/** A browser hands out the clipboard only in some places; where it does not, the button is not there. */
function Paste({ onText }: { onText: (text: string) => void }) {
  if (!navigator.clipboard?.readText || inTelegram) return null;
  return <Button icon={IconClipboard} onClick={() => navigator.clipboard.readText().then(onText, () => toast('Paste the code into the field.', 'warn'))}>Paste</Button>;
}

const wrongCode = (msg: string): string => {
  const text = msg || 'That code is wrong or over. Ask for a new one.';
  return text.charAt(0).toUpperCase() + text.slice(1);
};
