import { useEffect, useState } from 'react';
import { Toggle } from '../kit/Rows.tsx';
import { setRow } from '../settings/SettingRows.tsx';
import { useLink } from '../state/hooks.ts';
import type { Link } from '../types/link.ts';
import type { SettingRow } from '../types/registry.ts';
import css from './search.module.css';

const FRESH_MS = 15_000;
const read = new Map<string, { at: number; rows: Promise<SettingRow[]> }>();

/** Several hits of one panel ask for it once. */
function rowsOf(link: Link, panel: string): Promise<SettingRow[]> {
  const key = `${link.pc.name} ${panel}`;
  const known = read.get(key);
  if (known && Date.now() - known.at < FRESH_MS) return known.rows;
  const rows = link.request('settings.list', { panel }) as Promise<SettingRow[]>;
  read.set(key, { at: Date.now(), rows });
  rows.catch(() => read.delete(key));
  return rows;
}

/** The present value of a setting that was found, and its switch when it is one. */
export function RowValue({ panel, id }: { panel: string; id: string }) {
  const link = useLink()!;
  const [row, setRowState] = useState<SettingRow | null>(null);
  useEffect(() => {
    let mine = true;
    rowsOf(link, panel).then((rows) => { if (mine) setRowState(rows.find((one) => one.id === id) ?? null); }, () => {});
    return () => { mine = false; };
  }, [link, panel, id]);
  if (!row || row.absent) return null;
  if (row.kind === 'toggle') {
    return (
      <Toggle label={row.label} checked={Boolean(row.value)} onChange={(on) => setRow(link, row, on, (_, value) => {
        read.delete(`${link.pc.name} ${panel}`);
        setRowState({ ...row, value });
      })} />
    );
  }
  const value = row.options?.find(({ v }) => v === row.value)?.label ?? (Array.isArray(row.value) ? row.value.length : row.value);
  if (value === null || value === undefined || value === '' || typeof value === 'object' || row.kind === 'action') return null;
  return <span className={css.value} data-cut>{String(value)}{row.unit ? ` ${row.unit}` : ''}</span>;
}
