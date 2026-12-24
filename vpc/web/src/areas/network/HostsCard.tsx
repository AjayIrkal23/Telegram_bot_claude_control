import { IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Row, Section, useAct } from '../../core/index.ts';
import { Field, Form } from './common.tsx';
import css from './net.module.css';

const own = (ip: string): boolean => ip.startsWith('127.') || ip === '::1';

/** The names of other devices (/etc/hosts). What the system itself needs cannot be removed. */
export function HostsCard({ hosts }: { hosts: { ip: string; name: string }[] }) {
  const act = useAct();
  const [ip, setIp] = useState('');
  const [name, setName] = useState('');
  const add = async () => {
    await act('net.hosts.set', { add: [`${ip} ${name}`] });
    setIp('');
    setName('');
  };
  return (
    <Section title="Hosts file">
      {hosts.map((entry) => (
        <Row key={`${entry.ip} ${entry.name}`} title={entry.name} note={entry.ip}
          end={own(entry.ip) ? undefined : <Button kind="plain" icon={IconTrash} label={`Remove ${entry.name}`} onClick={() => act('net.hosts.set', { remove: [`${entry.ip} ${entry.name}`] })} />} />
      ))}
      <div className={css.pad}>
        <Form onSend={add} send="Add an entry" disabled={!ip || !name}>
          <Field label="Address" value={ip} onChange={setIp} />
          <Field label="Name" value={name} onChange={setName} />
        </Form>
      </div>
    </Section>
  );
}
