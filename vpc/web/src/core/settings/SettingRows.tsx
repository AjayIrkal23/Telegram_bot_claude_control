import { IconDotsVertical, IconRotate } from '@tabler/icons-react';
import { useState } from 'react';
import { runAct } from '../act/runAct.tsx';
import { Button } from '../kit/Button.tsx';
import { Choice, TextRow } from '../kit/Fields.tsx';
import { Row, Section, Toggle } from '../kit/Rows.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { SliderRow } from '../kit/Slider.tsx';
import { ErrorState, Loading } from '../kit/States.tsx';
import { useLink, useLinkState, usePc } from '../state/hooks.ts';
import { go } from '../state/nav.ts';
import type { Link } from '../types/link.ts';
import type { SettingRow } from '../types/registry.ts';
import { ListRow } from './ListRow.tsx';
import { useRows, type Rows } from './useRows.ts';

const WAITS = 'Keep or undo the change that is waiting first.';

/** Writes one row: through its own action where it has one, so that its level and its question hold, else as a setting. */
export async function setRow(link: Link, row: SettingRow, value: unknown, put: Rows['put']): Promise<void> {
  const answer = row.act
    ? await runAct(link, row.act.id, { ...row.act.args, [row.act.arg]: value }, { vars: { label: row.label, service: row.label } })   // not "Turn rdp on"
    : await runAct(link, 'settings.set', { id: row.id, value: JSON.stringify(value) }, {
      vars: { label: row.label, note: row.hint ? ` ${row.hint}` : '' }, ...(row.tap ? { askAs: 'tap' as const } : {}),
    });
  if (row.kind !== 'action' && !answer?.change) put(row.id, value);
}

/** The settings rows of a panel: `ids` only these, in this order. Every kind, greyed with its reason where the PC lacks it. */
export function SettingRows({ panel, ids }: { panel: string; ids?: string[] }) {
  const { rows, error, reload, put } = useRows(panel);
  // Rows that are there stay when only a later reading failed.
  if (error && (!rows || error.code === 'locked')) return <ErrorState error={error} onRetry={reload} />;
  if (!rows) return <Loading onRetry={reload} />;
  const shown = ids ? ids.flatMap((id) => rows.filter((row) => row.id === id)) : rows;
  if (!shown.length) return null;
  return <Section>{shown.map((row) => <OneRow key={row.id} row={row} put={put} reload={reload} />)}</Section>;
}

function OneRow({ row, put, reload }: { row: SettingRow; put: Rows['put']; reload: () => void }) {
  const link = useLink()!;
  const { changes, state } = useLinkState();
  const blocked = row.rev && changes.some(({ kind }) => kind !== 'count') ? WAITS : null;
  const absent = row.absent ?? blocked;
  const off = state !== 'ready';
  const set = (value: unknown) => setRow(link, row, value, put);
  const menu = row.act || row.kind === 'action' || row.kind === 'info' || absent ? undefined : <RowMenu row={row} link={link} reload={reload} />;
  const common = { label: row.label, note: row.hint, absent };
  switch (row.kind) {
    case 'toggle':
      return (
        <Row title={row.label} note={row.hint} absent={absent}
          end={<><Toggle label={row.label} checked={Boolean(row.value)} disabled={off} onChange={set} />{menu}</>} />
      );
    case 'choice':
      return <Choice {...common} value={row.value} options={row.options ?? []} onChange={set} disabled={off} menu={menu} />;
    case 'slider':
      return (
        <SliderRow {...common} value={Number(row.value)} min={row.min ?? 0} max={row.max ?? 100} step={row.step} unit={row.unit}
          onChange={set} disabled={off} end={menu} />
      );
    case 'number':
      return (
        <TextRow {...common} value={String(row.value ?? '')} unit={row.unit} inputMode="decimal" menu={menu}
          onSave={(text) => set(inRange(row, Number(text.replace(',', '.'))))} />
      );
    case 'text':
      return <TextRow {...common} value={String(row.value ?? '')} onSave={set} menu={menu} />;
    case 'list':
      return <ListRow row={row} absent={absent} onSave={set} menu={menu} />;
    case 'action':
      return <Row title={row.label} note={row.hint} absent={absent} end={<Button disabled={off} onClick={() => set(true)}>{runWord(row.label)}</Button>} />;
    default:
      return <InfoRow row={row} />;
  }
}

/** A number outside is moved to the nearest one that the PC takes; what is no number stays what it was. */
function inRange(row: SettingRow, value: number): number {
  if (Number.isNaN(value)) return Number(row.value);
  return Math.min(row.max ?? Infinity, Math.max(row.min ?? -Infinity, value));
}

/** "Empty the trash" is run with [Empty]: its first word, when that is a word of its own. */
const runWord = (label: string): string => (/^[A-Z][a-z]{2,9} /.test(label) ? label.split(' ')[0] : 'Run');

/** What only a window on the PC can do leads to the live screen. */
function InfoRow({ row }: { row: SettingRow }) {
  const pc = usePc();
  const value = Array.isArray(row.value) ? row.value.join(', ') : row.value === null || row.value === undefined ? '' : String(row.value);
  const live = /live screen/i.test(`${row.label} ${row.hint ?? ''} ${value}`);
  const long = value.length > 28;
  return (
    <Row title={row.label} absent={row.absent} note={[long || live ? value : '', row.hint].filter(Boolean).join(' ') || undefined}
      value={long || live ? undefined : value || undefined}
      end={live && <Button onClick={() => go([pc.name, 'screen'])}>Open the live screen</Button>} />
  );
}

function RowMenu({ row, link, reload }: { row: SettingRow; link: Link; reload: () => void }) {
  const [open, setOpen] = useState(false);
  const reset = async () => {
    setOpen(false);
    await runAct(link, 'settings.reset', { id: row.id }, { vars: { label: row.label } });
    reload();
  };
  return (
    <>
      <Button kind="plain" icon={IconDotsVertical} label={`More for ${row.label}`} onClick={() => setOpen(true)} />
      <Sheet open={open} onClose={() => setOpen(false)} title={row.label} pc={link.pc.name}>
        <Button wide icon={IconRotate} onClick={reset}>Reset to the default</Button>
      </Sheet>
    </>
  );
}
