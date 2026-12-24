import { useState } from 'react';
import { Button, ErrorState, Loading, Row, Screen, Section, useAct, usePc, useSession, useTopic, VpcError } from '../../core/index.ts';
import { Field, Form, Strip, useHas, useQuery } from './common.tsx';
import css from './net.module.css';
import type { Ping, PortRow, Published } from './types.ts';

export function PortsPage() {
  const { data, error, reload } = useQuery<{ rows: PortRow[] }>('net.ports');
  const pc = usePc();
  const has = useHas();
  return (
    <Screen title="Ports" wide actions={<Button onClick={reload}>Refresh</Button>}>
      <Strip />
      <Section title="Listening on this PC">
        {!data && (error ? <ErrorState error={error} onRetry={reload} /> : <Loading />)}
        {data && (
          <div className={css.table} data-sideways>
            <table>
              <thead><tr><th>Port</th><th>Program</th><th>Address</th><th>PID</th><th>User</th></tr></thead>
              <tbody>
                {data.rows.map((row, i) => (
                  <tr key={i}><td>{row.port}/{row.proto}</td><td>{row.process || 'unknown'}</td><td>{row.addr}</td><td>{row.pid ?? '—'}</td><td>{row.user || '—'}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && !data.rows.length && <p className={css.pad}>Nothing on {pc.name} listens.</p>}
      </Section>
      <Containers />
      {has('net.ping') && <PingCard />}
    </Screen>
  );
}

function Containers() {
  const { caps } = useSession();
  return caps.docker ? <Publications /> : null;
}

/** What Docker publishes, which the firewall does not hold back. */
function Publications() {
  const { data, error } = useTopic<Published>('containers');
  const rows = data?.rows.filter((c) => c.ports.some((p) => p.includes('->'))) ?? [];
  return (
    <div className={css.block}>
      <Section title="Published by containers">
        {!data && (error ? <ErrorState error={error} /> : <Loading count={2} />)}
        {rows.map((c) => <Row key={c.id} title={c.name} note={c.ports.filter((p) => p.includes('->')).join(', ')} mono />)}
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
  return (
    <div className={css.block}>
      <Section title="Ping">
        <div className={css.pad}>
          <Form onSend={ping} send="Ping" disabled={!host.trim()}>
            <Field label="Name or address" value={host} onChange={setHost} />
          </Form>
          {found && <p>{found.received} of {found.sent} answered{found.avg_ms !== null ? `, ${found.avg_ms} ms on average` : ''}.</p>}
          {result?.error && <p className={css.warn}>{result.error}</p>}
        </div>
      </Section>
    </div>
  );
}
