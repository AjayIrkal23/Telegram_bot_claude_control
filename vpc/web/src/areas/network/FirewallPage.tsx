import { IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, ErrorState, Loading, Row, Screen, Section, Segmented, Toggle, useAct, usePc } from '../../core/index.ts';
import { Field, Form, Strip, useHas, useQuery } from './common.tsx';
import css from './net.module.css';
import type { Firewall, Rule } from './types.ts';

export function FirewallPage() {
  const { data, error, reload } = useQuery<Firewall>('net.firewall.status');
  return (
    <Screen title="Firewall">
      <Strip />
      {!data && (error ? <ErrorState error={error} onRetry={reload} /> : <Loading />)}
      {data && <State data={data} reload={reload} />}
    </Screen>
  );
}

const closing = (data: Firewall): string =>
  data.would_close.length ? ` Other PCs then no longer reach: ${data.would_close.map((p) => `${p.port}${p.process ? ` (${p.process})` : ''}`).join(', ')}.` : '';

function State({ data, reload }: { data: Firewall; reload: () => void }) {
  const act = useAct();
  const pc = usePc();
  const has = useHas();
  const blocked = !data.active && !data.ssh_allowed;
  const rule = async (op: 'allow' | 'delete', port: number, proto: string, from: string) => {
    await act('net.firewall.rule', { op, port, proto, ...(from ? { from } : {}) });
    reload();
  };
  return (
    <>
      <Section note={blocked ? 'First allow port 22 (SSH). Without that rule nobody gets in from outside any more.' : 'Ports that Docker publishes are not blocked by this firewall.'}>
        <Row title="Firewall" note={`${data.active ? 'On' : 'Off'}; what no rule names is ${data.default_in === 'allow' ? 'let in' : 'kept out'}`}
          end={has('net.firewall.enable') ? <Toggle label="Firewall" checked={data.active} disabled={blocked} onChange={async (on) => {
            await act('net.firewall.enable', { on }, { vars: { note: on ? closing(data) : '' } });
            reload();
          }} /> : undefined} />
      </Section>
      {!data.active && data.would_close.length > 0 && (
        <div className={css.block}>
          <Section title="Would be closed when it is on" note={`Used by other devices now or waiting for them on ${pc.name}.`}>
            {data.would_close.map((port) => (
              <Row key={`${port.port}/${port.proto}`} title={`${port.port}/${port.proto}`} note={port.process || 'unknown program'} mono
                end={has('net.firewall.rule') ? <Button label={`Allow ${port.port}/${port.proto}`} onClick={() => rule('allow', port.port, port.proto, '')}>Allow</Button> : undefined} />
            ))}
          </Section>
        </div>
      )}
      <div className={css.block}>
        <Section title="Rules">
          {data.rules.map((one, i) => <RuleRow key={i} rule={one} remove={has('net.firewall.rule') ? rule : undefined} />)}
          {!data.rules.length && <p className={css.pad}>No rule yet.</p>}
        </Section>
      </div>
      {has('net.firewall.rule') && <Add onAdd={(port, proto, from) => rule('allow', port, proto, from)} />}
    </>
  );
}

function RuleRow({ rule, remove }: { rule: Rule; remove?: (op: 'delete', port: number, proto: string, from: string) => Promise<void> }) {
  const simple = rule.op === 'allow' && typeof rule.port === 'number' && rule.proto !== '';
  const title = `${rule.op === 'allow' ? 'Allow' : 'Deny'} ${rule.port}${rule.proto ? `/${rule.proto}` : ''}`;
  return (
    <Row title={title} note={[rule.from ? `from ${rule.from}` : 'from anywhere', !simple && 'change this one on the PC'].filter(Boolean).join(' · ')}
      end={simple && remove ? <Button kind="plain" icon={IconTrash} label={`Delete ${title}`} onClick={() => remove('delete', rule.port as number, rule.proto, rule.from)} /> : undefined} />
  );
}

function Add({ onAdd }: { onAdd: (port: number, proto: string, from: string) => Promise<void> }) {
  const [port, setPort] = useState('');
  const [proto, setProto] = useState<'tcp' | 'udp'>('tcp');
  const [from, setFrom] = useState('');
  const number = Number(port);
  return (
    <div className={css.block}>
      <Section title="Allow a port">
        <div className={css.pad}>
          <Segmented label="Protocol" value={proto} onChange={setProto} options={[{ v: 'tcp', label: 'TCP' }, { v: 'udp', label: 'UDP' }]} />
          <Form onSend={async () => { await onAdd(number, proto, from); setPort(''); }} send="Allow" disabled={!(Number.isInteger(number) && number >= 1 && number <= 65535)}>
            <Field label="Port" value={port} onChange={setPort} inputMode="numeric" max={5} />
            <Field label="Only from (address or network, empty for all)" value={from} onChange={setFrom} max={45} />
          </Form>
        </div>
      </Section>
    </div>
  );
}
