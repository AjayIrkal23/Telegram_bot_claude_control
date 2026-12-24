import { IconClipboardCopy, IconDownload, IconSend } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Empty, Screen, Section, toast, useAct, usePc, useSession } from '../../core/index.ts';
import css from './desktop.module.css';

/** The clipboard only on request, both ways; nothing is kept or synchronised. */
export function ClipboardPage() {
  const pc = usePc();
  const act = useAct();
  const { caps } = useSession();
  const [got, setGot] = useState<string | null>(null);
  const [text, setText] = useState('');
  // On Wayland the extension does it, which GNOME only loads at the next login.
  if (caps.mutter && !caps.extension) return <Screen title="Clipboard"><Empty text={`This comes after the next log-out at ${pc.name}.`} /></Screen>;

  const get = async () => setGot((await act('clip.get')).text);
  const copy = () => navigator.clipboard.writeText(got!).then(() => toast('Copied.'), () => toast('Select the text and copy it.', 'warn'));
  const send = async () => { await act('clip.set', { text }); setText(''); };

  return (
    <Screen title="Clipboard">
      <Section title={`From ${pc.name}`}>
        <div className={css.buttons}>
          <Button icon={IconDownload} onClick={get}>Get from PC</Button>
          {got !== null && <Button icon={IconClipboardCopy} onClick={copy}>Copy</Button>}
        </div>
        {got !== null && (got ? <pre className={css.clip} data-sideways>{got}</pre> : <p className={css.note}>{`The clipboard of ${pc.name} holds no text.`}</p>)}
      </Section>
      <Section title={`To ${pc.name}`}>
        <form className={css.form} onSubmit={(event) => { event.preventDefault(); void send().catch(() => {}); }}>
          <textarea value={text} onChange={(e) => setText(e.target.value)} aria-label="Text for the clipboard" placeholder="Paste here" maxLength={100000} rows={4} />
          <Button submit icon={IconSend} disabled={!text}>Send to PC</Button>
        </form>
      </Section>
    </Screen>
  );
}
