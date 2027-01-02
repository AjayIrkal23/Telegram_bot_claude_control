/** The browsers that came in with the password (ui-shell 4.4): each looks or controls, and each can be removed, all together signed out. */
import { runAct } from '../act/runAct.tsx';
import { askTap } from '../act/ask.tsx';
import { Button } from '../kit/Button.tsx';
import { Row, Section } from '../kit/Rows.tsx';
import { formatAgo, formatWhen } from '../lib/format.ts';
import { held } from '../pages/held.ts';
import { getLinks } from '../state/app.ts';
import { useLinkState, useTopic } from '../state/hooks.ts';
import { signOut } from '../state/login.ts';
import { toast } from '../state/overlays.ts';
import type { DeviceRow } from '../types/devices.ts';
import type { Link } from '../types/link.ts';

export function Browsers({ link }: { link: Link }) {
  const { unlocked } = useLinkState(link.pc.name);
  const { data } = useTopic<{ rows: DeviceRow[] }>('devices', undefined, { pause: !unlocked });
  const signedIn = data?.rows.filter((row) => row.login) ?? [];
  if (!signedIn.length) return null;
  const all = async () => {
    const where = getLinks().length === 1 ? link.pc.name : 'your PCs';
    const mine = held();
    const question = { title: 'Sign out everywhere?', does: 'Sign out', text: `Sign every password browser out of ${where}? ${mine.charAt(0).toUpperCase()}${mine.slice(1)} stays connected.` };
    if (!await askTap(link.pc, question)) return;
    await signOut(true).then((said) => toast(...said), (error: { msg?: string }) => toast(error.msg ?? 'That did not work.', 'warn'));
  };
  return (
    <Section title="Signed in with the password">
      {signedIn.map((row) => (
        <Row key={row.id} title={row.label} value={row.control === false ? 'looks' : 'controls'}
          note={[row.login && `since ${formatWhen(row.login.at)}`, row.last_used && `last used ${formatAgo(row.last_used)}`].filter(Boolean).join(' · ')}
          end={<Button kind="plain" onClick={() => void runAct(link, 'vpc.devices.remove', { device: row.id }, { vars: { label: row.label } }).catch(() => {})}>Remove</Button>} />
      ))}
      <Row title="Sign out everywhere" onClick={() => void all()} />
    </Section>
  );
}
