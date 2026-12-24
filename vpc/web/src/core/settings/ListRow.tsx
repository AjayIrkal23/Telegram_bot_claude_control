import { IconArrowDown, IconArrowUp, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState, type ReactNode } from 'react';
import { Button } from '../kit/Button.tsx';
import { Row, Section } from '../kit/Rows.tsx';
import { SearchField } from '../kit/SearchField.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import type { SettingRow } from '../types/registry.ts';
import css from './settings.module.css';

const FEW = 8;

/** A list: what is in it, and a sheet to add, take away and reorder. `options` name what may stand in it. */
export function ListRow({ row, absent, onSave, menu }: {
  row: SettingRow; absent?: string | null; onSave: (value: unknown[]) => Promise<unknown>; menu?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const items = Array.isArray(row.value) ? row.value as unknown[] : [];
  const name = (item: unknown) => row.options?.find(({ v }) => v === item)?.label ?? String(item);
  return (
    <>
      <Row title={row.label} absent={absent} note={row.hint} value={items.length === 1 ? name(items[0]) : `${items.length || 'none'}`}
        onClick={() => setOpen(true)} end={menu} />
      {open && <Editor row={row} items={items} name={name} onClose={() => setOpen(false)} onSave={onSave} />}
    </>
  );
}

function Editor({ row, items, name, onClose, onSave }: {
  row: SettingRow; items: unknown[]; name: (item: unknown) => string; onClose: () => void; onSave: (value: unknown[]) => Promise<unknown>;
}) {
  const [draft, setDraft] = useState(items);
  const [text, setText] = useState('');
  const move = (from: number, to: number) => setDraft((old) => {
    const next = [...old];
    next.splice(to, 0, ...next.splice(from, 1));
    return next;
  });
  const add = (item: unknown) => { setDraft((old) => [...old, item]); setText(''); };
  const left = (row.options ?? []).filter(({ v, label }) => !draft.includes(v) && label.toLowerCase().includes(text.toLowerCase()));
  const changed = JSON.stringify(draft) !== JSON.stringify(items);
  return (
    <Sheet open wide onClose={onClose} title={row.label}
      actions={<><Button onClick={onClose}>Cancel</Button><Button kind="primary" disabled={!changed} onClick={async () => { await onSave(draft); onClose(); }}>Save</Button></>}>
      {draft.length ? (
        <ul className={css.items}>
          {draft.map((item, i) => (
            <li key={`${name(item)}${i}`}>
              <span>{name(item)}</span>
              <Button kind="plain" icon={IconArrowUp} label={`Move ${name(item)} up`} disabled={i === 0} onClick={() => move(i, i - 1)} />
              <Button kind="plain" icon={IconArrowDown} label={`Move ${name(item)} down`} disabled={i === draft.length - 1} onClick={() => move(i, i + 1)} />
              <Button kind="plain" icon={IconTrash} label={`Remove ${name(item)}`} onClick={() => setDraft((old) => old.filter((_, at) => at !== i))} />
            </li>
          ))}
        </ul>
      ) : <p className={css.none}>Nothing in this list.</p>}
      {row.options ? (
        <Section title="Add">
          {row.options.length > FEW && <div className={css.find}><SearchField value={text} onChange={setText} placeholder="Find" /></div>}
          {left.slice(0, 50).map(({ v, label }) => <Row key={String(v)} title={label} icon={IconPlus} onClick={() => add(v)} />)}
        </Section>
      ) : (
        <form className={css.add} onSubmit={(event) => { event.preventDefault(); if (text.trim()) add(text.trim()); }}>
          <input value={text} onChange={(event) => setText(event.target.value)} aria-label={`Add to ${row.label}`} autoComplete="off" autoCapitalize="off" spellCheck={false} />
          <Button submit icon={IconPlus} disabled={!text.trim()}>Add</Button>
        </form>
      )}
    </Sheet>
  );
}
