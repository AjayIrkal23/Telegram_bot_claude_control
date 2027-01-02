import { IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Row, Screen, Section, Segmented, Toggle, useAct, usePc } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { Failed, Field, Form, Held, Strip, useFirst, useHas, useQuery, useUntil } from './common.tsx';
import css from './net.module.css';
import type { Firewall, Rule } from './types.ts';

export function FirewallPage() {
  const { data, error, reload } = useQuery<Firewall>('net.firewall.status');
  return (
    <Screen title="Firewall">
      {data && <Silent />}
      <Strip />
      {!data && <Unread error={error} again={reload} />}
      {data && <Failed error={error} again={reload} />}
      {data && <Held><State data={data} reload={reload} /></Held>}
    </Screen>
  );
}

/** As many as fit into a question: a PC that others use may have more than a hundred, and the page has them all. */
const NAMED = 8;

/** What the question says of the ports that close: a row for each, and one sentence. */
function closing({ would_close: ports }: Firewall) {
  if (!ports.length) return { vars: { note: '' } };
  const more = ports.length - NAMED;
  return {
    vars: { note: ` Other PCs then no longer reach ${more > 0 ? `these ports and ${more} more` : ports.length > 1 ? 'these ports' : 'this port'}.` },
    lines: ports.slice(0, NAMED).map((port) => ({ name: `${port.port}/${port.proto}`, note: port.process || 'unknown program' })),
  };
}

/** Why it cannot be switched on: SSH has no rule yet, or it has one and another rule before it shuts it out all the same. */
const noSsh = (data: Firewall): string =>
  data.rules.some((one) => one.op === 'allow' && one.port === 22 && one.proto !== 'udp')
    ? 'One of the rules keeps SSH (port 22) out. Take that one away on the PC first.'
    : 'First allow port 22 (SSH). Without that rule nobody gets in from outside any more.';

function State({ data, reload }: { data: Firewall; reload: () => Promise<void> }) {
  const act = useAct();
  const pc = usePc();
  const has = useHas();
  const until = useUntil(data);
  const [closes, rest] = useFirst(data.would_close, NAMED);
  const blocked = !data.active && !data.ssh_allowed;
  const rule = async (op: 'allow' | 'delete', port: number, proto: string, from: string) => {
    // A rule without a protocol (`ufw allow 80`) is deleted without one. The question is short; the rule stands in a row below it.
    await act('net.firewall.rule', { op, port, ...(proto ? { proto } : {}), ...(from ? { from } : {}) },
      { vars: { op: op === 'allow' ? 'add' : 'delete' }, lines: [{ name: `Allow ${port}${proto ? `/${proto}` : ''}`, note: from ? `from ${from}` : 'from anywhere' }] });
    await reload();
  };
  return (
    <>
      <Section note={blocked ? noSsh(data) : 'Ports that Docker publishes are not blocked by this firewall.'}>
        <Row title="Firewall" note={data.active ? `On: what no rule names is ${data.default_in === 'allow' ? 'let in' : 'kept out'}` : 'Off: everything is let in'}
          end={has('net.firewall.enable') ? <Toggle label="Firewall" checked={data.active} disabled={blocked} onChange={async (on) => {
            await act('net.firewall.enable', { on }, on ? closing(data) : { vars: { note: '' } });
            await reload();
            await until((now) => now.active === on);
          }} /> : undefined} />
      </Section>
      {!data.active && data.would_close.length > 0 && (
        <div className={`${css.block} ${css.apart}`}>
          <Section title="Would be closed when it is on" note={`Used by other devices now or waiting for them on ${pc.name}.`}>
            {closes.map((port) => (
              <Row key={`${port.port}/${port.proto}`} title={`${port.port}/${port.proto}`} note={port.process || 'unknown program'}
                end={has('net.firewall.rule') ? <Button label={`Allow ${port.port}/${port.proto}`} onClick={() => rule('allow', port.port, port.proto, '')}>Allow</Button> : undefined} />
            ))}
            {rest}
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
  const simple = rule.op === 'allow' && typeof rule.port === 'number';
  // A narrow rule comes as its own words, which name the protocol and the source already.
  const words = typeof rule.port === 'string' && rule.port.includes(' ');
  const title = `${rule.op === 'allow' ? 'Allow' : 'Deny'} ${rule.port}${rule.proto && !words ? `/${rule.proto}` : ''}`;
  return (
    <Row title={title} note={[!words && (rule.from ? `from ${rule.from}` : 'from anywhere'), !simple && 'change this one on the PC'].filter(Boolean).join(' · ')}
      end={simple && remove ? <Button kind="plain" icon={IconTrash} label={`Delete ${title}`} onClick={() => remove('delete', rule.port as number, rule.proto, rule.from)} /> : undefined} />
  );
}

function Add({ onAdd }: { onAdd: (port: number, proto: string, from: string) => Promise<void> }) {
  const [port, setPort] = useState('');
  const [proto, setProto] = useState<'tcp' | 'udp'>('tcp');
  const [from, setFrom] = useState('');
  const number = /^\d{1,5}$/.test(port.trim()) ? Number(port) : 0;        // `Number` alone also takes 0x50 and 1e3
  const add = async () => {
    await onAdd(number, proto, from.trim());
    setPort('');
    setFrom('');
  };
  return (
    <div className={css.block}>
      <Section title="Allow a port">
        <div className={css.pad}>
          <Segmented label="Protocol" value={proto} onChange={setProto} options={[{ v: 'tcp', label: 'TCP' }, { v: 'udp', label: 'UDP' }]} />
          <Form onSend={add} send="Allow" disabled={number < 1 || number > 65535}>
            <Field label="Port" value={port} onChange={setPort} inputMode="numeric" max={5} />
            <Field label="Only from (address or network, empty for all)" value={from} onChange={setFrom} max={45} />
          </Form>
        </div>
      </Section>
    </div>
  );
}
