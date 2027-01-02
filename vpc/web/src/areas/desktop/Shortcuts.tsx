import { IconRotate, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Row, SearchField, Section, Sheet, useAct, usePc, useSession, useSystem, type SettingRow } from '../../core/index.ts';
import { KeyInput } from './KeyInput.tsx';
import { keysText } from './keys.ts';
import css from './desktop.module.css';

/** Every shortcut of this PC's GNOME, found by its words; a tap changes its keys or puts the default back. */
export function Shortcuts({ rows, reload }: { rows: SettingRow[]; reload: () => void }) {
  const { superKey } = useSystem();
  const [find, setFind] = useState('');
  const [open, setOpen] = useState<string | null>(null);
  const word = find.trim().toLowerCase();
  const all = rows.filter((row) => row.id.startsWith('shortcuts.'));
  const text = (row: SettingRow) => ((row.value as string[] | null) ?? []).filter(Boolean).map((k) => keysText(k, superKey)).join(', ') || 'Off';
  const shown = all.filter((row) => !word || `${row.label} ${row.id} ${text(row)}`.toLowerCase().includes(word));
  const row = all.find((one) => one.id === open);
  if (!all.length) return null;
  /** What runs on these keys besides the shortcut `id`, one of GNOME's or one of his own. */
  const takenBy = (binding: string, id: string) => {
    const same = (keys: string) => keysText(keys, superKey).toLowerCase().split(' + ').sort().join('+');
    const own = (rows.find((one) => one.id === 'custom')?.value ?? []) as { name: string; binding: string }[];
    return all.find((one) => one.id !== id && ((one.value as string[] | null) ?? []).some((k) => k && same(k) === same(binding)))?.label
      ?? own.find((one) => one.binding && same(one.binding) === same(binding))?.name;
  };
  return (
    <>
      <SearchField value={find} onChange={setFind} placeholder="Find a shortcut" />
      <Section title="Shortcuts">
        {/* The keys below the words, as with his own: beside them they squeeze a long name into a column of single words. */}
        {shown.map((one) => <Row key={one.id} title={one.label} note={text(one)} absent={one.absent} onClick={() => setOpen(one.id)} />)}
        {!shown.length && <Row title="No shortcut has these words." />}
      </Section>
      {row && <ShortcutSheet key={row.id} row={row} takenBy={(binding) => takenBy(binding, row.id)} onClose={() => setOpen(null)} reload={reload} />}
    </>
  );
}

type SheetProps = { row: SettingRow; takenBy: (binding: string) => string | undefined; onClose: () => void; reload: () => void };

function ShortcutSheet({ row, takenBy, onClose, reload }: SheetProps) {
  const pc = usePc();
  const act = useAct();
  const { superKey } = useSystem();
  const off = useSession().state !== 'ready';
  const [typed, setTyped] = useState<string | null>(null);
  const [asked, setAsked] = useState(false);
  // His change belongs to the keys that the PC had then, as on Displays; else the sheet shows the PC's.
  const keys = ((row.value as string[] | null) ?? []).filter(Boolean);
  const real = JSON.stringify(keys);
  const [own, setOwn] = useState<{ from: string; keys: string[] } | null>(null);
  if (own && own.from !== real) { setOwn(null); setAsked(false); }
  const draft = own?.from === real ? own.keys : keys;
  const setDraft = (change: (old: string[]) => string[]) => setOwn((old) => ({ from: real, keys: change(old?.from === real ? old.keys : keys) }));
  const vars = { label: row.label, note: '' };
  const add = (binding: string) => setDraft((old) => (old.includes(binding) ? old : [...old, binding]));
  // Keys that he chose and did not add belong to what he saves; the question shows them in the list.
  const ask = () => { if (typed) add(typed); setTyped(null); setAsked(true); };
  const save = async () => {
    await act('settings.set', { id: row.id, value: JSON.stringify(draft) }, { vars });
    reload();
    onClose();
  };
  const reset = async () => {
    // The page's own question: the button of the registry's would repeat the whole name of the shortcut.
    await act('settings.reset', { id: row.id }, { vars, before: 'Reset this shortcut on {pc}? {label}: its keys go back to the default.' });
    reload();
    onClose();
  };
  /** What changes, and what has the new keys already. */
  const change = () => {
    const said = (some: string[]) => some.map((k) => keysText(k, superKey)).join(', ');
    const added = draft.filter((k) => !keys.includes(k));
    const removed = keys.filter((k) => !draft.includes(k));
    const what = [added.length && `adds ${said(added)}`, removed.length && `takes away ${said(removed)}`].filter(Boolean).join(' and ');
    const taken = added.flatMap((k) => { const other = takenBy(k); return other ? [`${keysText(k, superKey)} is used by “${other}” already.`] : []; });
    return [what ? `This ${what} on ${pc.name}.` : `The keys stay as they are on ${pc.name}.`, ...taken].join(' ');
  };
  return (
    <Sheet open onClose={onClose} title={row.label} pc={pc.name}
      actions={asked
        ? <><Button onClick={() => setAsked(false)}>Cancel</Button><Button kind="primary" disabled={off} onClick={save}>{`Yes, change it on ${pc.name}`}</Button></>
        : <><Button icon={IconRotate} disabled={off} onClick={reset}>Reset</Button><Button kind="primary" disabled={off} onClick={ask}>Save</Button></>}>
      <i className={css.named} hidden />
      <Section title="Keys">
        {draft.map((binding, i) => (
          <Row key={binding} title={keysText(binding, superKey)}
            end={<Button kind="plain" icon={IconTrash} label={`Remove ${keysText(binding, superKey)}`} onClick={() => setDraft((old) => old.filter((_, at) => at !== i))} />} />
        ))}
        {!draft.length && <Row title="Off: no keys run this." />}
      </Section>
      {asked ? <p className={css.ask} role="status">{change()}</p> : <KeyInput onAdd={add} onDraft={setTyped} />}
    </Sheet>
  );
}
