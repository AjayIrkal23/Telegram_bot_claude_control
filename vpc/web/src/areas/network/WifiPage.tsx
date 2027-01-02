import { IconLock, IconWifi, IconWifi0, IconWifi1, IconWifi2 } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Row, Section, toast, Toggle, useAct, usePc, useSession } from '../../core/index.ts';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Failed, NetPage, useFirst, useHas, useUntil } from './common.tsx';
import { JoinSheet } from './JoinSheet.tsx';
import css from './net.module.css';
import { SavedNetworks } from './SavedNetworks.tsx';
import type { Net, Network } from './types.ts';
import { band, onlyWifi } from './words.ts';

const bars = (signal: number) => (signal >= 75 ? IconWifi : signal >= 50 ? IconWifi2 : signal >= 25 ? IconWifi1 : IconWifi0);
/** An open network may encrypt by itself: then its word is OWE, or OWE-TM while it also lets older devices in. It has no password. */
const secured = (security: string) => !['', 'OWE', 'OWE-TM'].includes(security);

export function WifiPage() {
  return <NetPage title="Wi-Fi" nm>{(net) => <Wifi net={net} />}</NetPage>;
}

function Wifi({ net }: { net: Net }) {
  const act = useAct();
  const pc = usePc();
  const has = useHas();
  const only = onlyWifi(net.devices);
  const enabled = net.wifi?.enabled ?? false;
  const until = useUntil(net);
  const turn = async (on: boolean) => {
    await act('net.wifi.radio', { on });
    await until((now) => now.wifi?.enabled === on);
  };
  if (!net.wifi) return <p className={css.note}>{pc.name} has no Wi-Fi card.</p>;
  return (
    <>
      <div className={css.apart}>
        <Section note={only && enabled && has('net.wifi.radio') ? `Wi-Fi is ${pc.name}'s only link: ${has('net.wifi.off_for') ? 'use "Off for a while" in place of the switch' : `without it ${pc.name} would not be reached any more`}.` : undefined}>
          <Row title="Wi-Fi" note={enabled ? net.wifi.ssid ?? 'Not connected' : 'Off'}
            end={has('net.wifi.radio') ? <Toggle label="Wi-Fi" checked={enabled} disabled={only && enabled} onChange={turn} /> : undefined} />
          {enabled && has('net.wifi.off_for') && <ForAWhile title="Off for a while" id="net.wifi.off_for" />}
          {enabled && has('net.airplane_for') && <ForAWhile title="Flight mode" id="net.airplane_for" />}
        </Section>
      </div>
      {enabled && <Networks />}
      <div className={css.block}><SavedNetworks only={only} /></div>
    </>
  );
}

/** One row, not three wide buttons under a title: the networks are what he comes for, and they begin below it. */
function ForAWhile({ title, id }: { title: string; id: string }) {
  const act = useAct();
  return (
    <Row title={title} end={[1, 5, 15].map((minutes) => (
      <Button key={minutes} label={`${title}: ${minutes} min`} onClick={() => act(id, { minutes })}>{`${minutes} min`}</Button>
    ))} />
  );
}

function Networks() {
  const act = useAct();
  const has = useHas();
  const pc = usePc();
  const { caps } = useSession();
  const { data, error, stale, again } = useAsked<{ rows: Network[] }>('wifi');
  const [rows, rest] = useFirst(data?.rows ?? []);                 // the one in use comes first, then the strongest
  const [joining, setJoining] = useState<Network | 'hidden' | null>(null);
  const tap = (one: Network) => {
    if (one.active || !has(one.saved_uuid ? 'net.wifi.connect' : 'net.wifi.join')) return undefined;
    const vars = { name: one.ssid };
    if (one.saved_uuid) return () => act('net.wifi.connect', { uuid: one.saved_uuid }, { vars });
    if (!secured(one.security)) return () => act('net.wifi.join', { ssid: one.ssid_b64, hidden: false }, { vars });
    return () => setJoining(one);
  };
  // The list is read every ten seconds, so what the search finds is not there at once.
  const scan = async () => {
    await act('net.wifi.scan');
    toast('Looking around. The list is new in a few seconds.');
  };
  return (
    <div className={css.block}>
      <Section title="In reach" action={has('net.wifi.scan') ? <Button onClick={scan}>Scan</Button> : undefined}>
        {!data && <Unread error={error} again={again} part />}
        {data && <Failed error={error} again={again} />}
        <div className={`${css.list} ${stale ? css.stale : ''}`}>
          {rows.map((one) => {
            const Signal = bars(one.signal);
            return (
              <Row key={one.ssid_b64} selected={one.active} value={`${one.signal} %`}
                lead={<span className={css.signal}><IconWifi size={20} stroke={1.6} aria-hidden="true" /><Signal size={20} stroke={1.6} aria-hidden="true" /></span>}
                title={<>{one.ssid} {secured(one.security) && <IconLock size={14} aria-label="Password needed" />}</>}
                note={[one.active && 'Connected', band(one.freq), secured(one.security) ? one.security : 'Open',one.saved_uuid && !one.active && 'Saved'].filter(Boolean).join(' · ')}
                // A saved one has its user and certificate already.
                absent={one.security.includes('802.1X') && !one.saved_uuid ? `Needs a user and a certificate: join it ${caps.desktop ? 'on the live screen' : `at ${pc.name} itself`}.` : null}
                onClick={tap(one)} />
            );
          })}
        </div>
        {rest}
        {data && !data.rows.length && <p className={css.pad}>No network is in reach. Press Scan to look again.</p>}
      </Section>
      {has('net.wifi.join') && <div className={css.buttons}><Button onClick={() => setJoining('hidden')}>Join a hidden network</Button></div>}
      {joining && (
        <JoinSheet open onClose={() => setJoining(null)} ssid={joining === 'hidden' ? undefined : joining.ssid} b64={joining === 'hidden' ? undefined : joining.ssid_b64} />
      )}
    </div>
  );
}
