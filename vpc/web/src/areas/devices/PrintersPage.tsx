import { useState } from 'react';
import { Badge, Button, Empty, go, Row, Section, useAct, usePc } from '../../core/index.ts';
import { DevicePage, useHas } from './common.tsx';
import css from './dev.module.css';
import { PrintFile } from './PrintFile.tsx';
import type { Printer } from './types.ts';

export function PrintersPage() {
  return <DevicePage<{ rows: Printer[] }> title="Printers" topic="printers">{(data) => <Inside rows={data.rows} />}</DevicePage>;
}

const STATE: Record<string, string> = { idle: 'Ready', printing: 'Printing', stopped: 'Stopped' };

function Inside({ rows }: { rows: Printer[] }) {
  const pc = usePc();
  return (
    <>
      {rows.map((printer) => <Queue key={printer.name} printer={printer} />)}
      {!rows.length && <Empty text={`${pc.name} has no printer.`} />}
      <p className={css.note}>Add a printer on the live screen.</p>
      <div className={css.buttons}><Button onClick={() => go([pc.name, 'screen'])}>Open the screen</Button></div>
    </>
  );
}

function Queue({ printer }: { printer: Printer }) {
  const act = useAct();
  const has = useHas();
  const [printing, setPrinting] = useState(false);
  const name = { printer: printer.name };
  const stopped = printer.state === 'stopped';
  const toggle = stopped ? 'print.resume' : 'print.pause';
  return (
    <div className={css.block}>
      <Section title={printer.name} action={printer.default ? <Badge>default</Badge> : undefined}>
        <Row title={STATE[printer.state] ?? printer.state} note={printer.reason || undefined} />
        {printer.jobs.map((job) => (
          <Row key={job.id} title={job.title} note={`${job.user} · ${job.id}`}
            end={has('print.cancel') ? <Button label={`Cancel ${job.title}`} onClick={() => act('print.cancel', { job: job.id })}>Cancel</Button> : undefined} />
        ))}
        <div className={css.buttons}>
          {has(toggle) && <Button onClick={() => act(toggle, name)}>{stopped ? 'Resume' : 'Pause'}</Button>}
          {has('print.testpage') && <Button onClick={() => act('print.testpage', name, { vars: name })}>Test page</Button>}
          {has('print.file') && <Button onClick={() => setPrinting(true)}>Print a file</Button>}
          {!printer.default && has('print.default') && <Button onClick={() => act('print.default', name, { vars: name })}>Make default</Button>}
          {has('print.remove') && <Button kind="danger" onClick={() => act('print.remove', name, { vars: name })}>Remove</Button>}
        </div>
      </Section>
      {printing && <PrintFile printer={printer.name} onClose={() => setPrinting(false)} />}
    </div>
  );
}
