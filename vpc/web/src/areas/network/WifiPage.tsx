import { IconLock, IconWifi, IconWifi0, IconWifi1, IconWifi2 } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, ErrorState, Loading, Row, Section, Toggle, useAct, usePc, useTopic } from '../../core/index.ts';
import { NetPage, useHas } from './common.tsx';
import { JoinSheet } from './JoinSheet.tsx';
import css from './net.module.css';
import { SavedNetworks } from './SavedNetworks.tsx';
import type { Net, Network } from './types.ts';
import { band, onlyWifi } from './words.ts';

const bars = (signal: number) => (signal >= 75 ? IconWifi : signal >= 50 ? IconWifi2 : signal >= 25 ? IconWifi1 : IconWifi0);
const secured = (security: string) => security !== '' && security !== 'OWE';

export function WifiPage() {
  return <NetPage title="Wi-Fi">{(net) => <Wifi net={net} />}</NetPage>;
}

function Wifi({ net }: { net: Net }) {
  const act = useAct();
  const pc = usePc();
  const has = useHas();
  const only = onlyWifi(net.devices);
  const enabled = net.wifi?.enabled ?? false;
  if (!net.wifi) return <p className={css.note}>{pc.name} has no Wi-Fi card.</p>;
  return (
    <>
      <Section note={only && enabled ? `Wi-Fi is ${pc.name}'s only link: use "Off for a while" in place of the switch.` : undefined}>
        <Row title="Wi-Fi" note={enabled ? net.wifi.ssid ?? 'Not connected' : 'Off'}
          end={has('net.wifi.radio') ? <Toggle label="Wi-Fi" checked={enabled} disabled={only && enabled} onChange={(on) => act('net.wifi.radio', { on })} /> : undefined} />
      </Section>
      {enabled && (
        <>
          {has('net.wifi.off_for') && <ForAWhile title="Off for a while" id="net.wifi.off_for" />}
          {has('net.airplane_for') && <ForAWhile title="Flight mode for a while" id="net.airplane_for" />}
          <Networks />
        </>
      )}
      <div className={css.block}><SavedNetworks /></div>
    </>
  );
}

function ForAWhile({ title, id }: { title: string; id: string }) {
  const act = useAct();
  return (
    <div className={css.block}>
      <Section title={title}>
        <div className={css.buttons}>
          {[1, 5, 15].map((minutes) => (
            <Button key={minutes} label={`${title}: ${minutes} min`} onClick={() => act(id, { minutes })}>{`${minutes} min`}</Button>
          ))}
        </div>
      </Section>
    </div>
  );
}

function Networks() {
  const act = useAct();
  const has = useHas();
  const { data, error, stale } = useTopic<{ rows: Network[] }>('wifi');
  const [joining, setJoining] = useState<Network | 'hidden' | null>(null);
  const tap = (one: Network) => {
    if (one.active || !has(one.saved_uuid ? 'net.wifi.connect' : 'net.wifi.join')) return undefined;
    const vars = { name: one.ssid };
    if (one.saved_uuid) return () => act('net.wifi.connect', { uuid: one.saved_uuid }, { vars });
    if (!secured(one.security)) return () => act('net.wifi.join', { ssid: one.ssid_b64, hidden: false }, { vars });
    return () => setJoining(one);
  };
  return (
    <div className={css.block}>
      <Section title="In reach" action={has('net.wifi.scan') ? <Button onClick={() => act('net.wifi.scan')}>Scan</Button> : undefined}>
        {!data && (error ? <ErrorState error={error} /> : <Loading />)}
        <div className={stale ? css.stale : undefined}>
          {data?.rows.map((one) => (
            <Row key={one.ssid_b64} icon={bars(one.signal)} selected={one.active} value={`${one.signal} %`}
              title={<>{one.ssid} {secured(one.security) && <IconLock size={14} aria-label="Password needed" />}</>}
              note={[one.active && 'Connected', band(one.freq), one.security || 'Open', one.saved_uuid && !one.active && 'Saved'].filter(Boolean).join(' · ')}
              absent={one.security.includes('802.1X') ? 'Needs a user and a certificate: join it on the live screen.' : null}
              onClick={tap(one)} />
          ))}
        </div>
        {data && !data.rows.length && <p className={css.pad}>No network is in reach. Press Scan to look again.</p>}
      </Section>
      {has('net.wifi.join') && <div className={css.buttons}><Button onClick={() => setJoining('hidden')}>Join a hidden network</Button></div>}
      {joining && (
        <JoinSheet open onClose={() => setJoining(null)} ssid={joining === 'hidden' ? undefined : joining.ssid} b64={joining === 'hidden' ? undefined : joining.ssid_b64} />
      )}
    </div>
  );
}
