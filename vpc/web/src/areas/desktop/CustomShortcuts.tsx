import { IconPlus, IconTrash } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { Button, Row, Section, Sheet, useAct, usePc, useSession, useSystem, type SettingRow } from '../../core/index.ts';
import { KeyInput } from './KeyInput.tsx';
import { keysText } from './keys.ts';
import css from './desktop.module.css';

type Entry = { name: string; command: string; binding: string };

/** His own shortcuts: a name, a command that the PC runs when the keys are pressed there, and the keys. */
export function CustomShortcuts({ row, reload }: { row: SettingRow; reload: () => void }) {
  const pc = usePc();
  const act = useAct();
  const { superKey } = useSystem();
  const off = useSession().state !== 'ready';
  const [adding, setAdding] = useState(false);
  const [gone, setGone] = useState<number | null>(null);
  const [entry, setEntry] = useState<Entry>({ name: '', command: '', binding: '' });
  const [typed, setTyped] = useState<string | null>(null);       // chosen and not added: [Save] takes it along
  const keys = typed ?? entry.binding;
  // The row is old until the PC is read again, and the next list built from it would undo the one just saved.
  const [saved, setSaved] = useState<Entry[] | null>(null);
  useEffect(() => setSaved(null), [row]);
  const entries = saved ?? (row.value as Entry[] | null) ?? [];
  const going = gone === null ? undefined : entries[gone];
  const store = async (next: Entry[]) => {
    await act('settings.set', { id: row.id, value: JSON.stringify(next) }, { vars: { label: row.label, note: '' } });
    setSaved(next);
    reload();
  };
  const ready = entry.name.trim() && entry.command.trim();
  const add = async () => {
    await store([...entries, { name: entry.name.trim(), command: entry.command.trim(), binding: keys }]);
    setAdding(false);
    setEntry({ name: '', command: '', binding: '' });
  };
  return (
    <>
      <Section title={row.label} action={<Button kind="plain" icon={IconPlus} disabled={off} onClick={() => { setTyped(null); setAdding(true); }}>Add</Button>}>
        {entries.map((one, i) => (
          <Row key={`${one.name}${i}`} title={one.name} note={<><b>{keysText(one.binding, superKey)}</b><br />{one.command}</>}
            end={<Button kind="plain" icon={IconTrash} label={`Remove ${one.name}`} disabled={off} onClick={() => setGone(i)} />} />
        ))}
        {!entries.length && <Row title="None yet." />}
      </Section>
      {going && (
        <Sheet open onClose={() => setGone(null)} title={`Remove this shortcut on ${pc.name}?`} pc={pc.name}
          actions={<><Button onClick={() => setGone(null)}>Cancel</Button><Button kind="danger" disabled={off} onClick={async () => { await store(entries.filter((one) => one !== going)); setGone(null); }}>Remove</Button></>}>
          <Row title={going.name} note={going.command} />
        </Sheet>
      )}
      <Sheet open={adding} onClose={() => setAdding(false)} title={`A new shortcut on ${pc.name}`} pc={pc.name}
        actions={<><Button onClick={() => setAdding(false)}>Cancel</Button><Button kind="primary" disabled={!ready || off} onClick={add}>Save</Button></>}>
        <div className={css.form}>
          <input value={entry.name} onChange={(e) => setEntry({ ...entry, name: e.target.value })} aria-label="Name" placeholder="Name" maxLength={80} />
          <input value={entry.command} onChange={(e) => setEntry({ ...entry, command: e.target.value })} aria-label="Command" placeholder="Command"
            maxLength={500} autoCapitalize="off" spellCheck={false} />
          <p className={css.note}>{keys ? keysText(keys, superKey) : 'No keys yet.'}</p>
          <KeyInput onAdd={(binding) => setEntry({ ...entry, binding })} onDraft={setTyped} />
        </div>
      </Sheet>
    </>
  );
}
