import { useState } from 'react';
import { Badge, Row, Section } from '../../core/index.ts';
import type { AptRow } from './types.ts';
import { WORDS } from './words.ts';

const FIRST = 10;
const SPARE = 2;          // a row "Show 1 more" would take the place of that one

/** What apt would upgrade. girni has 200 of them, so the first ones stand for all until he asks: below them come the snaps and the switches. */
export function AptList({ rows, picked, onToggle, note, empty }: {
  rows: AptRow[]; picked: string[]; note: string; empty: string;
  /** Not given where nothing can be chosen. */
  onToggle?: (name: string) => void;
}) {
  const [all, setAll] = useState(false);
  const shown = all || rows.length <= FIRST + SPARE ? rows : rows.slice(0, FIRST);
  return (
    <Section title={`${WORDS.programs}: ${rows.length}`} note={note || undefined}>
      {shown.map((row) => (
        <Row key={row.name} title={row.name} note={row.from ? `${row.from} to ${row.to}` : `new, ${row.to}`}
          selected={picked.includes(row.name)} onClick={onToggle ? () => onToggle(row.name) : undefined}
          value={row.security ? <Badge tone="line">security</Badge> : undefined} />
      ))}
      {shown.length < rows.length && <Row title={`Show ${rows.length - shown.length} more`} onClick={() => setAll(true)} />}
      {!rows.length && <Row title={empty} />}
    </Section>
  );
}
