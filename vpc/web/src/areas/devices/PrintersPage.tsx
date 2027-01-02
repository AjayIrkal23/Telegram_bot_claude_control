import { useState } from 'react';
import { Badge, Button, Empty, go, Row, Screen, Section, useAct, useLinkState, usePc, useSession, useSystem } from '../../core/index.ts';
import { serves } from '../../core/system.ts';
import { DevicePage, useHas } from './common.tsx';
import css from './dev.module.css';
import { PrintFile } from './PrintFile.tsx';
import type { Printer } from './types.ts';
import { useSet } from './useSet.ts';

export function PrintersPage() {
  const pc = usePc();
  const { caps } = useSession();
  // Without CUPS the PC refuses every button of a printer (contracts 29, line 5.1).
  if (caps.printing === false) return <Screen title="Printers"><Empty text={`${pc.name} has no print service.`} /></Screen>;
  return <DevicePage<{ rows: Printer[] }> title="Printers" topic="printers">{(data) => <Inside rows={data.rows} />}</DevicePage>;
}

const STATE: Record<string, string> = { idle: 'Ready', printing: 'Printing', stopped: 'Stopped' };

function Inside({ rows }: { rows: Printer[] }) {
  const pc = usePc();
  const { system } = useSystem();
  const live = serves(useLinkState(), 'screen');
  // A PC without a desktop has no live screen to add one on. `lpadmin` comes with CUPS, which a Windows PC does not have.
  const add = live ? 'Add a printer on the live screen.'
    : `Add ${rows.length ? 'a printer' : 'it'} at ${pc.name} itself${system === 'linux' ? ', or with a terminal: sudo\u00a0lpadmin\u00a0…' : '.'}`;
  const open = live ? <Button onClick={() => go([pc.name, 'screen'])}>Open the live screen</Button> : null;
  if (!rows.length) return <Empty text={`${pc.name} has no printer.`} note={add} action={open} />;
  return (
    <>
      {rows.map((printer) => <Queue key={printer.name} printer={printer} />)}
      <p className={css.note}>{add}</p>
      {open && <div className={css.buttons}>{open}</div>}
    </>
  );
}

function Queue({ printer }: { printer: Printer }) {
  const send = useAct();
  const act = useSet('printers');
  const has = useHas();
  const [printing, setPrinting] = useState(false);
  const name = { printer: printer.name };
  const stopped = printer.state === 'stopped';
  const toggle = stopped ? 'print.resume' : 'print.pause';
  return (
    <div className={css.block}>
      <Section title={printer.name} action={printer.default ? <Badge>default</Badge> : undefined}>
        <Row title={STATE[printer.state] ?? printer.state} note={printer.reason || undefined} />
        <div className={css.apart}>
          {printer.jobs.map((job) => (
            <Row key={job.id} title={job.title} note={[job.user, job.title !== job.id && job.id].filter(Boolean).join(' · ')}
              end={has('print.cancel') ? <Button label={`Cancel ${job.title}`} onClick={() => act('print.cancel', { job: job.id })}>Cancel</Button> : undefined} />
          ))}
        </div>
        <div className={css.buttons}>
          {has(toggle) && <Button onClick={() => act(toggle, name)}>{stopped ? 'Resume' : 'Pause'}</Button>}
          {has('print.testpage') && <Button onClick={() => send('print.testpage', name, { vars: name })}>Test page</Button>}
          {has('print.file') && <Button onClick={() => setPrinting(true)}>Print a file</Button>}
          {!printer.default && has('print.default') && <Button onClick={() => act('print.default', name, { vars: name })}>Make default</Button>}
          {has('print.remove') && <Button kind="danger" onClick={() => act('print.remove', name, { vars: name })}>Remove</Button>}
        </div>
      </Section>
      {printing && <PrintFile printer={printer.name} onClose={() => setPrinting(false)} />}
    </div>
  );
}
