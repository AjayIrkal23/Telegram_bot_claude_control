/** One PC of the list (ui-shell 7.1): where it is, what it runs, what is wrong with it, and taking it off. */
import { IconCopy } from '@tabler/icons-react';
import { Button } from '../../kit/Button.tsx';
import { PcScope } from '../../kit/PcBadge.tsx';
import { Row, Section } from '../../kit/Rows.tsx';
import { Sheet } from '../../kit/Sheet.tsx';
import { formatWhen } from '../../lib/format.ts';
import { usePc } from '../../state/hooks.ts';
import { toast } from '../../state/overlays.ts';
import type { PcsTopic, PeerRow } from '../../types/pcs.ts';
import { Installer } from './Installer.tsx';
import css from './pcs.module.css';
import { older } from './usePcs.ts';

/** `row`: none for a PC that stands on the bot alone. */
export function PcSheet({ data, name, row, onClose, onTakeOff }: {
  data: PcsTopic; name: string; row?: PeerRow; onClose: () => void; onTakeOff: () => unknown;
}) {
  const own = usePc();
  const { me } = data;
  const mine = name === me.name;
  const host = mine ? me.host : row?.host;
  const build = mine ? me.build : row?.build;
  const copy = () => navigator.clipboard.writeText(host!).then(() => toast('Address copied'), () => toast('Copying is not allowed here.', 'warn'));
  return (
    <Sheet open onClose={onClose} title={name} pc={name}>
      {/* Its sign is that of the PC in the list; what is done here is done by the PC whose list it is. */}
      <PcScope pc={own} className={css.stack}>
      <Section>
        {host && <Row title="Address" note={host} end={<Button kind="plain" icon={IconCopy} label="Copy the address" onClick={copy} />} />}
        {row?.since && <Row title={`In your list since ${new Date(row.since * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })}`} />}
        {row && <Row title={row.online ? `${me.name} and ${name} reach each other` : `${me.name} cannot reach ${name} just now`}
          note={row.online || !row.heard ? undefined : `Last heard of ${formatWhen(row.heard)}`} />}
        {build && <Row title="Version" value={build} />}
      </Section>
      {row?.away && <p className={css.say}>Not installed at the moment. After a new setup it is back by itself.</p>}
      {row?.outdated && <p className={css.say}>{row.outdated === 'that' ? name : me.name} speaks an older version of the link. Update it.</p>}
      {row?.old_token && <p className={css.say}>{name} still has the old token of this bot. Set it under New token while it is connected, or at that PC: <code>sudo vpc bot</code></p>}
      {row && older(row.build, me.build) && (
        <div className={css.block}>
          <p className={css.say}>{name} has version <span className={css.whole}>{row.build}</span>. This PC has <span className={css.whole}>{me.build}</span>. Copy it to {name} and open it there.</p>
          <Installer data={data} shared={row.shared} />
        </div>
      )}
      {!mine && (
        <div className={css.answers}>
          <Button wide kind="danger" onClick={onTakeOff}>Take off the list</Button>
        </div>
      )}
      </PcScope>
    </Sheet>
  );
}
