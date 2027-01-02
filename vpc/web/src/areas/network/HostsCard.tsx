import { IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Row, Section, useAct } from '../../core/index.ts';
import { Field, Form, useFirst, useUntil } from './common.tsx';
import css from './net.module.css';
import type { SavedList } from './types.ts';

type Entry = SavedList['hosts'][number];

/** What programs of the system look for (vpc/root/verbs/hosts.py, `_needed`). The PC refuses its own name by itself. */
const needed = ({ ip, name }: Entry): boolean =>
  ip === '127.0.1.1' || ((ip.startsWith('127.') || ip === '::1') && /^(localhost|ip6-)/i.test(name));

/** The names of other devices (/etc/hosts). What the system itself needs cannot be removed. */
export function HostsCard({ hosts, more = 0 }: { hosts: Entry[]; more?: number }) {
  const act = useAct();
  const until = useUntil(hosts);
  const [ip, setIp] = useState('');
  const [name, setName] = useState('');
  // Several lines of the file may say the same.
  const [entries, rest] = useFirst([...new Map(hosts.map((entry) => [`${entry.ip} ${entry.name}`, entry]))]);
  const add = async () => {
    await act('net.hosts.set', { add: [`${ip.trim()} ${name.trim()}`] }, { vars: { note: ` New: ${name.trim()} (${ip.trim()}).` } });
    setIp('');
    setName('');
  };
  const remove = async (line: string, entry: Entry) => {
    await act('net.hosts.set', { remove: [line] }, { vars: { note: ` Without ${entry.name} (${entry.ip}).` } });
    await until((now) => !now.some((one) => one.ip === entry.ip && one.name === entry.name));
  };
  return (
    <Section title="Hosts file">
      {entries.map(([line, entry]) => (
        <Row key={line} title={entry.name} note={entry.ip}
          end={needed(entry) ? undefined : <Button kind="plain" icon={IconTrash} label={`Remove ${entry.name}`} onClick={() => remove(line, entry)} />} />
      ))}
      {rest}
      {more > 0 && <p className={css.pad}>{more === 1 ? 'One more entry is' : `${more} more entries are`} not shown.</p>}
      <div className={css.pad}>
        <Form onSend={add} send="Add an entry" disabled={!ip.trim() || !name.trim()}>
          <Field label="Address" value={ip} onChange={setIp} />
          <Field label="Name" value={name} onChange={setName} />
        </Form>
      </div>
    </Section>
  );
}
