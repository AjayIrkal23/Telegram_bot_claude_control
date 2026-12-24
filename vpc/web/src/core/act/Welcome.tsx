import { useState } from 'react';
import { TextRow } from '../kit/Fields.tsx';
import { Button } from '../kit/Button.tsx';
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
  const close = (value: string) => { setOpen(false); done(value); };
  return (
    <Sheet open={open} onClose={() => close('')} title="Name this browser" pc={link.pc.name}
      actions={<Button kind="primary" onClick={() => close(name)}>Go on</Button>}>
      <TextRow label="Name" value={name} maxLength={40} onSave={setName} />
    </Sheet>
  );
}
