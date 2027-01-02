import { IconDots, IconRotate } from '@tabler/icons-react';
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
  const { button, before, picked } = asked(row, value);
  const answer = row.act
    ? await runAct(link, row.act.id, { ...row.act.args, [row.act.arg]: value }, { vars: { label: row.label, service: row.label }, button })   // not "Turn rdp on"
    : await runAct(link, 'settings.set', { id: row.id, value: JSON.stringify(value) }, {
      vars: { label: row.label, note: row.hint ? ` ${row.hint}` : '', ...picked }, button, before, ...(row.tap ? { askAs: 'tap' as const } : {}),
    });
  if (row.kind !== 'action' && !answer?.change) put(row.id, value);
}

/** The question of a setting in the words of its kind, and the deed in a few words for its button: never "Change Clear …". */
function asked(row: SettingRow, value: unknown): { button: string; before?: string; picked?: { value: string } } {
  if (row.kind === 'toggle') {
    const deed = `Turn ${value ? 'on' : 'off'}`;
    return { button: deed, before: `${deed} {label} on {pc}?{note}` };
  }
  if (row.kind === 'action') return { button: runWord(row.label), before: '{label} on {pc}?{note}' };
  const label = row.kind === 'choice' ? row.options?.find(({ v }) => v === value)?.label : undefined;
  return { button: 'Change it', ...(label ? { before: '{label} on {pc}: {value}?{note}', picked: { value: label } } : {}) };
}

/**
 * The settings rows of a panel: `ids` only these, in this order. Every kind, greyed with its reason where the PC lacks it.
 * `title`: what a row shows where the page says the rest of its name already. A switch, the menu and a question still say all of it.
 */
export function SettingRows({ panel, ids, title }: { panel: string; ids?: string[]; title?: (row: SettingRow) => string }) {
  const { rows, error, reload, put } = useRows(panel);
  // Rows that are there stay when only a later reading failed.
  if (error && (!rows || error.code === 'locked')) return <ErrorState error={error} onRetry={reload} />;
  if (!rows) return <Loading onRetry={reload} />;
  const shown = ids ? ids.flatMap((id) => rows.filter((row) => row.id === id)) : rows;
  if (!shown.length) return null;
  return <Section>{shown.map((row) => <OneRow key={row.id} row={row} name={title?.(row) ?? row.label} put={put} reload={reload} />)}</Section>;
}

function OneRow({ row, name, put, reload }: { row: SettingRow; name: string; put: Rows['put']; reload: () => void }) {
  const link = useLink()!;
  const { changes, state } = useLinkState();
  const blocked = row.rev && changes.some(({ kind }) => kind !== 'count') ? WAITS : null;
  const absent = row.absent ?? blocked;
  const off = state !== 'ready';
  const set = (value: unknown) => setRow(link, row, value, put);
  const menu = row.act || row.kind === 'action' || row.kind === 'info' || absent || row.default === false ? undefined : <RowMenu row={row} link={link} reload={reload} />;
  const common = { label: name, note: row.hint, absent };
  switch (row.kind) {
    case 'toggle':
      return (
        <Row title={name} note={row.hint} absent={absent}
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
        <TextRow {...common} note={[takes(row), row.hint].filter(Boolean).join('. ') || undefined} value={String(row.value ?? '')} unit={row.unit}
          inputMode="decimal" menu={menu} accepts={(text) => fits(row, numberOf(text))} onSave={(text) => set(numberOf(text))} />
      );
    case 'text':
      return <TextRow {...common} value={String(row.value ?? '')} onSave={set} menu={menu} />;
    case 'list':
      return <ListRow row={{ ...row, label: name }} absent={absent} onSave={set} menu={menu} />;
    case 'action':
      return <Row title={name} note={row.hint} absent={absent} end={<Button disabled={off} onClick={() => set(true)}>{runWord(name)}</Button>} />;
    default:
      return <InfoRow row={{ ...row, label: name }} />;
  }
}

const numberOf = (text: string): number => (text.trim() ? Number(text.replace(',', '.')) : NaN);

const fits = ({ min = -Infinity, max = Infinity }: SettingRow, value: number): boolean => Number.isFinite(value) && value >= min && value <= max;

/** "1 to 36", where the PC names the limits (its registry or what its desktop answers). */
function takes({ min, max }: SettingRow): string {
  if (min !== undefined && max !== undefined) return `${min} to ${max}`;
  if (min !== undefined) return `${min} or more`;
  return max !== undefined ? `${max} or less` : '';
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
    await runAct(link, 'settings.reset', { id: row.id }, { vars: { label: row.label }, button: 'Reset' });
    reload();
  };
  return (
    <>
      <Button kind="plain" icon={IconDots} label={`More for ${row.label}`} onClick={() => setOpen(true)} />
      <Sheet open={open} onClose={() => setOpen(false)} title={row.label} pc={link.pc.name}>
        <Button wide icon={IconRotate} onClick={reset}>Reset to the default</Button>
      </Sheet>
    </>
  );
}
