import { IconRefresh } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import { Button, Row, Screen, Section, useAct, usePc, useSession, VpcError } from '../../core/index.ts';
import { useAway } from '../devices/common.tsx';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Failed, Field, Form, Held, isShut, Strip, useFirst, useHas, useQuery } from './common.tsx';
import css from './net.module.css';
import type { Ping, PortRow, Published } from './types.ts';

export function PortsPage() {
  const { data, error, reload } = useQuery<{ rows: PortRow[] }>('net.ports');
  const pc = usePc();
  const has = useHas();
  const away = useAway();
  // The PC lists them as they were opened; by number he finds one.
  const [rows, rest] = useFirst([...(data?.rows ?? [])].sort((a, b) => a.port - b.port || a.proto.localeCompare(b.proto)));
  const shut = !data && isShut(error);           // what the containers publish comes with the unlock too
  return (
    <Screen title="Ports" wide actions={<Button kind="plain" icon={IconRefresh} label="Refresh" disabled={away} onClick={reload} />}>
      {data && <Silent />}
      <Strip />
      <Section title="Listening on this PC">
        {!data && <Unread error={error} again={reload} />}
        {data && <Failed error={error} again={reload} />}
        {data && data.rows.length > 0 && (
          <div className={css.table} data-sideways>
            <table>
              <thead><tr><th>Port</th><th>Program</th><th>Address</th><th>PID</th><th>User</th></tr></thead>
              <tbody>
                {rows.map((row, i) => (
                  <tr key={i}><td>{row.port}/{row.proto}</td><td>{row.process || 'unknown'}</td><td>{row.addr}</td><td>{row.pid ?? '—'}</td><td>{row.user || '—'}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {rest}
        {data && !data.rows.length && <p className={css.pad}>Nothing on {pc.name} listens.</p>}
      </Section>
      {!shut && <Containers />}
      {has('net.ping') && <Held><PingCard /></Held>}
    </Screen>
  );
}

function Containers() {
  const { caps } = useSession();
  return caps.docker ? <Publications /> : null;
}

/** What Docker publishes, which the firewall does not hold back. */
function Publications() {
  const { data, error, again } = useAsked<Published>('containers');
  const rows = data?.rows.filter((c) => c.ports.some((p) => p.includes('->'))) ?? [];
  return (
    <div className={css.block}>
      <Section title="Published by containers">
        {!data && <Unread error={error} again={again} count={2} part />}
        {data && <Failed error={error} again={again} />}
        {rows.map((c) => <Row key={c.id} title={c.name} note={c.ports.filter((p) => p.includes('->')).join(', ').replaceAll('->', '→')} mono />)}
        {data && !rows.length && <p className={css.pad}>No container publishes a port.</p>}
      </Section>
    </div>
  );
}

function PingCard() {
  const act = useAct();
  const [host, setHost] = useState('');
  const [result, setResult] = useState<{ found?: Ping; error?: string } | null>(null);
  const ping = async () => {
    setResult(null);
    try {
      setResult({ found: await act('net.ping', { host: host.trim() }, { quiet: true }) });
    } catch (error) {
      setResult({ error: (error as VpcError).msg });
    }
  };
  const found = result?.found;
  // The answer is the last line of the page, on a phone below the bar with the tabs.
  const said = useRef<HTMLParagraphElement>(null);
  useEffect(() => { said.current?.scrollIntoView({ block: 'nearest' }); }, [result]);
  return (
    <div className={css.block}>
      <Section title="Ping">
        <div className={css.pad}>
          <Form onSend={ping} send="Ping" disabled={!host.trim()}>
            <Field label="Name or address" value={host} onChange={setHost} />
          </Form>
          {found && <p ref={said} className={css.said} role="status">{`${found.host}: ${found.received} of ${found.sent} answered${found.avg_ms !== null ? `, ${found.avg_ms} ms on average` : ''}.`}</p>}
          {result?.error && <p ref={said} className={css.wrong} role="status">{result.error}</p>}
        </div>
      </Section>
    </div>
  );
}
