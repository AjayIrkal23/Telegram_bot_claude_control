import { useId, useState } from 'react';
import { Button } from '../kit/Button.tsx';
import css from '../kit/fields.module.css';
import { Sheet } from '../kit/Sheet.tsx';
import { passkeysWork } from '../lib/passkey.ts';
import { present } from '../state/overlays.ts';
import { deviceName } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import { runAct } from './runAct.tsx';
import { offerPasskey } from './unlock.tsx';

/** A browser was let in by its number: it gets a name, and its owner a quicker way for the next time. */
export async function welcome(link: Link, own: boolean): Promise<void> {
  const name = await present<string>((done) => <Name link={link} done={done} />);
  const { ready, methods } = link.get();
  if (name && ready && name !== ready.device.label) {
    await runAct(link, 'vpc.devices.rename', { device: ready.device.id, label: name }, { quiet: true }).catch(() => {});
  }
  if (own && passkeysWork() && !methods.includes('passkey')) await offerPasskey(link);
}

function Name({ link, done }: { link: Link; done: (name: string) => void }) {
  const [open, setOpen] = useState(true);
  const [name, setName] = useState(deviceName());
  const id = useId();
  const close = (value: string) => { setOpen(false); done(value.trim()); };
  // A plain field: what stands in it is the name, whether he pressed Enter or "Go on".
  return (
    <Sheet open={open} onClose={() => close('')} title="Name this browser" pc={link.pc.name}
      actions={<Button kind="primary" onClick={() => close(name)}>Go on</Button>}>
      <form className={css.field} onSubmit={(event) => { event.preventDefault(); close(name); }}>
        <label htmlFor={id}>Name</label>
        <div className={css.inputs}>
          <input id={id} value={name} maxLength={40} onChange={(event) => setName(event.target.value)} autoComplete="off" spellCheck={false} />
        </div>
      </form>
    </Sheet>
  );
}
