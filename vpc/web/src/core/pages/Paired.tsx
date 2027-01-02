import { IconBrowser, IconDeviceLaptop, IconDeviceMobile, IconDots, IconLock, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { askTap } from '../act/ask.tsx';
import { lockEverything } from '../act/lockAll.ts';
import { useAct } from '../act/useAct.ts';
import { Button } from '../kit/Button.tsx';
import { TextRow } from '../kit/Fields.tsx';
import { Badge, Row, Section, Toggle } from '../kit/Rows.tsx';
import { Screen } from '../kit/Screen.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { ErrorState, Loading } from '../kit/States.tsx';
import { formatAgo, formatTime } from '../lib/format.ts';
import { useLink, useLinkState, usePc, usePcs, useTopic } from '../state/hooks.ts';
import { asVpcError } from '../net/error.ts';
import { go } from '../state/nav.ts';
import { toast } from '../state/overlays.ts';
import { useSystem } from '../system.ts';
import { inTelegram } from '../telegram/telegram.ts';
import type { DeviceRow } from '../types/devices.ts';
import { Approve } from './Approve.tsx';
import { hisPhone } from './held.ts';
import { useOwnPageMissing } from './OwnPage.tsx';
import { PairCode } from './PairCode.tsx';
import css from './pages.module.css';

/** The phones and browsers that may control this PC. */
export function Paired({ rest }: { rest: string[] }) {
  return rest[0] === 'approve' ? <Approve /> : <Devices />;
}

function Devices() {
  const pc = usePc();
  const first = usePcs()[0].name;
  const link = useLink()!;
  const act = useAct();
  const { data, error } = useTopic<{ rows: DeviceRow[]; browser_door: boolean }>('devices');
  const away = useLinkState().state === 'offline';
  const missing = useOwnPageMissing(link);
  const [chosen, setChosen] = useState<string | null>(null);
  const [adding, setAdding] = useState<'code' | 'own' | null>(null);
  const rows = [...(data?.rows ?? [])].sort((a, b) => Number(b.this) - Number(a.this) || (b.last_used ?? 0) - (a.last_used ?? 0));
  const device = rows.find(({ id }) => id === chosen);
  const terminal = useSystem().system === 'windows' ? 'PowerShell' : 'terminal';
  /** False: the PC refuses new browsers for an hour after three wrong numbers, and this says so. */
  const openDoor = async (quiet = false) => {
    const answer = await act('vpc.web.door', { open: true }, { quiet }) as { asking?: boolean; until?: number | null };
    if (answer?.asking !== false) return true;
    toast(`Three wrong numbers: no new browser may ask until ${formatTime(answer.until!)}.`, 'warn', pc.name);
    return false;
  };
  const browser = async () => {
    try {
      if (!await openDoor(true)) return;
    } catch (error) {
      toast(asVpcError(error).msg, 'warn', pc.name);
      return;
    }
    go([pc.name, 'settings', 'paired', 'approve']);
  };
  const door = async (open: boolean) => {
    // Closing it from a browser ends this very page.
    if (!open && !inTelegram && !await askTap(pc, {
      title: `Close the browser door of ${pc.name}?`, does: `Close the browser door of ${pc.name}`,
      text: 'This browser is out at once too, until you switch it on in the app inside Telegram.',
    })) return;
    await (open ? openDoor() : act('vpc.web.door', { open }));
  };
  return (
    <Screen title="Paired devices">
      <Section>
        <Row icon={IconLock} title="Lock everything" note={`Ends every unlock, screen and ${terminal} view. Needs no PIN.`} onClick={lockEverything} />
      </Section>
      {error && (!data || error.code === 'locked') ? <ErrorState error={error} /> : !data ? <Loading count={3} /> : (
        <fieldset className={css.told} disabled={away}>
          <Section title={`${rows.length} ${rows.length === 1 ? 'device controls' : 'devices control'} ${pc.name}`}>
            {rows.map((row) => (
              <Row key={row.id} icon={row.phone ? IconDeviceMobile : row.door === 'web' ? IconBrowser : IconDeviceLaptop} title={row.label} note={about(row)}
                value={row.this ? <Badge>This one</Badge> : undefined}
                end={<Button kind="plain" icon={IconDots} label={`More for ${row.label}`} onClick={() => setChosen(row.id)} />} />
            ))}
          </Section>
          <Section>
            <Row icon={IconPlus} title="Add a device" note="Shows a code and a QR code" onClick={() => setAdding('code')} />
            <Row icon={IconBrowser} title="Connect a browser" note="By the number that it shows" onClick={browser} />
            {missing && (
              <Row icon={IconDeviceMobile} title={`Not ready for when ${first} is off`} note={`Connect ${hisPhone()} to ${pc.name}'s own page once`}
                end={<Button onClick={() => setAdding('own')}>Set up</Button>} />
            )}
          </Section>
          <Section title="Browsers">
            <Row title="Browser door" note={data.browser_door ? 'Connected browsers get in, and new ones may ask'
              : 'No browser gets in, also none of yours, until you switch it on in the app inside Telegram'}
              end={<Toggle label="Browser door" checked={data.browser_door} onChange={door} />} />
            <Row icon={IconTrash} title="Remove all browsers" danger={!away} onClick={() => act('vpc.devices.remove_browsers')} />
          </Section>
        </fieldset>
      )}
      <Sheet open={Boolean(device)} onClose={() => setChosen(null)} title={device?.label ?? ''} pc={pc.name}>
        {device && (
          <div className={css.stack}>
            <TextRow label="Name" value={device.label} maxLength={40} onSave={(label) => act('vpc.devices.rename', { device: device.id, label })} />
            <Button wide kind="danger" icon={IconTrash} onClick={async () => {
              setChosen(null);
              await act('vpc.devices.remove', { device: device.id }, { vars: { label: device.label } });
            }}>Remove</Button>
          </div>
        )}
      </Sheet>
      <Sheet open={adding !== null} onClose={() => setAdding(null)} title={adding === 'own' ? `For when ${first} is off` : 'Add a device'} pc={pc.name}>
        <PairCode link={link} help={adding === 'own' ? <>In the chat: {pc.name} › Status › Paired devices › Open {pc.name}'s page. Paste the code there.</>
          : <>Open the app on the other device, choose {pc.name}, and paste or scan the code there.</>} />
      </Sheet>
    </Screen>
  );
}

/** Door, kind and last use, in one line. */
function about(row: DeviceRow): string {
  const kind = row.phone ? 'phone' : 'computer';
  const door = row.door === 'tg' ? `Telegram, ${kind}` : row.browser && row.browser !== row.label ? row.browser : `Browser, ${kind}`;
  const used = row.this ? null : row.last_used ? `used ${formatAgo(row.last_used)}` : 'never used';       // a mark beside it says "This one"
  return [door, used].filter(Boolean).join(' · ');
}
