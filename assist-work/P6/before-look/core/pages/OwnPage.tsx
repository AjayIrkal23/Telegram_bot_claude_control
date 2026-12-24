import { useState } from 'react';
import { PairCode } from './PairCode.tsx';
import { Button } from '../kit/Button.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { hasOwnPage } from '../state/app.ts';
import { useLinkState, usePcs, useTopicState } from '../state/hooks.ts';
import type { DeviceRow } from '../types/devices.ts';
import type { Link } from '../types/link.ts';
import css from './card.module.css';

/**
 * While the first PC is off, only the page of the other one loads, and for the phone that is another origin with a key of its
 * own. True when that is still to be done; null while the PC has not said, which needs the unlock.
 */
export function useOwnPageMissing(link: Link): boolean | null {
  const { unlocked } = useLinkState(link.pc.name);
  const need = hasOwnPage(link.pc) && window.location.host !== link.pc.host;
  const { data } = useTopicState('devices', {}, { pc: link.pc.name, pause: !need || !unlocked });
  if (!need || !data) return need ? null : false;
  return !(data as { rows: DeviceRow[] }).rows.some((row) => row.phone && row.origin === `https://${link.pc.host}`);
}

export function OwnPageNote({ link }: { link: Link }) {
  const [open, setOpen] = useState(false);
  const first = usePcs()[0].name;
  if (!useOwnPageMissing(link)) return null;
  return (
    <div className={css.note}>
      <p>Not ready for when {first} is off</p>
      <Button onClick={() => setOpen(true)}>Set up</Button>
      <Sheet open={open} onClose={() => setOpen(false)} title={`For when ${first} is off`} pc={link.pc.name}>
        <PairCode link={link} help={(
          <>In the chat: {link.pc.name} › Status › Paired devices › Open {link.pc.name}'s page. Paste the code there.</>
        )} />
      </Sheet>
    </div>
  );
}
