import { IconRotate, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Row, SearchField, Section, Sheet, useAct, usePc, useSystem, type SettingRow } from '../../core/index.ts';
import { KeyInput } from './KeyInput.tsx';
import { keysText } from './keys.ts';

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
  return (
    <>
      <SearchField value={find} onChange={setFind} placeholder="Find a shortcut" />
      <Section title="Shortcuts">
        {shown.map((one) => <Row key={one.id} title={one.label} value={text(one)} absent={one.absent} onClick={() => setOpen(one.id)} />)}
        {!shown.length && <Row title="No shortcut has these words." />}
      </Section>
      {row && <ShortcutSheet key={row.id} row={row} onClose={() => setOpen(null)} reload={reload} />}
    </>
  );
}

function ShortcutSheet({ row, onClose, reload }: { row: SettingRow; onClose: () => void; reload: () => void }) {
  const pc = usePc();
  const act = useAct();
  const { superKey } = useSystem();
  const [draft, setDraft] = useState<string[]>(((row.value as string[] | null) ?? []).filter(Boolean));
  const [asked, setAsked] = useState(false);
  const vars = { label: row.label, note: '' };
  const save = async () => {
    await act('settings.set', { id: row.id, value: JSON.stringify(draft) }, { vars });
    reload();
    onClose();
  };
  const reset = async () => {
    await act('settings.reset', { id: row.id }, { vars });
    reload();
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title={row.label} pc={pc.name}
      actions={asked
        ? <><Button onClick={() => setAsked(false)}>Cancel</Button><Button kind="primary" onClick={save}>{`Yes, change it on ${pc.name}`}</Button></>
        : <><Button icon={IconRotate} onClick={reset}>Reset</Button><Button kind="primary" onClick={() => setAsked(true)}>Save</Button></>}>
      <Section title="Keys">
        {draft.map((binding, i) => (
          <Row key={binding} title={keysText(binding, superKey)}
            end={<Button kind="plain" icon={IconTrash} label={`Remove ${keysText(binding, superKey)}`} onClick={() => setDraft(draft.filter((_, at) => at !== i))} />} />
        ))}
        {!draft.length && <Row title="Off: no keys run this." />}
      </Section>
      <KeyInput onAdd={(binding) => setDraft((old) => (old.includes(binding) ? old : [...old, binding]))} />
    </Sheet>
  );
}
