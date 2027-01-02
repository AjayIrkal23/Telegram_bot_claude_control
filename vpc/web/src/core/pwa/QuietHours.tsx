import { useId, useState } from 'react';
import { Button } from '../kit/Button.tsx';
import { Row, Toggle } from '../kit/Rows.tsx';
import { useBusy } from '../kit/useBusy.ts';
import css from './pwa.module.css';

const FIRST = '22:30-07:00';

/** "22:30-07:00" in the time of the PC, '' for none. */
export function QuietHours({ value, onChange }: { value: string; onChange: (quiet: string) => Promise<void> }) {
  return (
    <>
      <Row title="Quiet hours" note="No sound, except for Access." end={<Toggle label="Quiet hours" checked={value !== ''} onChange={(on) => onChange(on ? FIRST : '')} />} />
      {value && <Times key={value} value={value} onSave={onChange} />}
    </>
  );
}

function Times({ value, onSave }: { value: string; onSave: (quiet: string) => Promise<void> }) {
  const id = useId();
  const [[from, to], set] = useState(value.split('-'));
  const [busy, run] = useBusy();
  const next = `${from}-${to}`;
  const wrong = !from || !to ? 'Both need a time.' : from === to ? 'From and To have to be two different times.' : '';
  return (
    <form className={css.times} onSubmit={(event) => { event.preventDefault(); if (!wrong) void run(() => onSave(next)); }}>
      <div>
        <label htmlFor={`${id}a`}>From</label>
        <input id={`${id}a`} type="time" required value={from} onChange={(event) => set([event.target.value, to])} />
      </div>
      <div>
        <label htmlFor={`${id}b`}>To</label>
        <input id={`${id}b`} type="time" required value={to} onChange={(event) => set([from, event.target.value])} />
      </div>
      {(next !== value || busy) && <Button submit kind="primary" busy={busy} disabled={Boolean(wrong)}>Save</Button>}
      {wrong && <p role="status">{wrong}</p>}
    </form>
  );
}
