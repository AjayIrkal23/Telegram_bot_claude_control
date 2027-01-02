import { IconClipboardCopy, IconDownload, IconSend } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Empty, ErrorState, Screen, Section, toast, useAct, usePc, useSession, VpcError } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { NoAnswer } from '../overview/Unread.tsx';
import { useNever } from '../overview/useNever.ts';
import { useSubmit } from './useSubmit.ts';
import css from './desktop.module.css';

/** The clipboard only on request, both ways; nothing is kept or synchronised. */
export function ClipboardPage() {
  const pc = usePc();
  const act = useAct();
  const { caps, unlocked, state } = useSession();
  const [got, setGot] = useState<string | null>(null);
  const [text, setText] = useState('');
  const { busy, onSubmit } = useSubmit(async () => { await act('clip.set', { text }); setText(''); });
  if (useNever()) return <Screen title="Clipboard"><NoAnswer /></Screen>;
  // A password may be in what was read: nothing is on view while the PC is locked, and the page says so, as the others do.
  if (!unlocked) return <Screen title="Clipboard"><ErrorState error={new VpcError('locked', `${pc.name} is locked.`)} /></Screen>;
  // On Wayland the extension does it, which GNOME only loads at the next login.
  if (caps.mutter && !caps.extension) return <Screen title="Clipboard"><Empty text={`This comes after the next log-out at ${pc.name}.`} /></Screen>;

  const get = async () => setGot((await act('clip.get')).text);
  // A browser without a clipboard (`navigator.clipboard` missing) throws at once, one that refuses answers later.
  const copy = async () => {
    try { await navigator.clipboard.writeText(got!); toast('Copied.'); } catch { toast('Select the text and copy it.', 'warn'); }
  };

  return (
    <Screen title="Clipboard">
      <Silent />
      <Section title={`From ${pc.name}`}>
        <div className={css.buttons}>
          <Button icon={IconDownload} disabled={state !== 'ready'} onClick={get}>Get from PC</Button>
          {got !== null && <Button icon={IconClipboardCopy} onClick={copy}>Copy</Button>}
        </div>
        {got !== null && (got ? <pre className={css.clip} data-sideways>{got}</pre> : <p className={css.note}>{`The clipboard of ${pc.name} holds no text.`}</p>)}
      </Section>
      <Section title={`To ${pc.name}`}>
        <form className={css.form} onSubmit={onSubmit}>
          <textarea value={text} onChange={(e) => setText(e.target.value)} aria-label="Text for the clipboard" placeholder="Paste here" maxLength={100000} rows={4} />
          <Button submit icon={IconSend} busy={busy} disabled={!text || state !== 'ready'}>Send to PC</Button>
        </form>
      </Section>
    </Screen>
  );
}
