import { IconCheck } from '@tabler/icons-react';
import { useId, useState, type ReactNode } from 'react';
import { haptic } from '../telegram/haptic.ts';
import type { IconType } from '../types/area.ts';
import { Button } from './Button.tsx';
import css from './fields.module.css';
import { Row } from './Rows.tsx';
import { Sheet } from './Sheet.tsx';
import { useBusy } from './useBusy.ts';

export type Option<T> = { v: T; label: string; note?: string; absent?: string };
export type ChoiceProps<T> = {
  label: string; value: T; options: Option<T>[]; onChange: (value: T) => unknown; note?: string; icon?: IconType; absent?: string | null;
  disabled?: boolean; menu?: ReactNode;
};

const same = (a: unknown, b: unknown) => a === b || JSON.stringify(a) === JSON.stringify(b);

/** A row with the present value; the options open in a sheet. */
export function Choice<T>({ label, value, options, onChange, note, icon, absent, disabled, menu }: ChoiceProps<T>) {
  const [open, setOpen] = useState(false);
  const [busy, run] = useBusy();
  const shown = options.find((option) => same(option.v, value))?.label ?? (value === null || value === undefined ? '—' : String(value));
  return (
    <>
      <Row title={label} note={note} icon={icon} absent={absent} value={busy ? <span className={css.ring} /> : <span data-whole>{shown}</span>}
        onClick={disabled ? undefined : () => { if (!busy) setOpen(true); }} end={menu} />
      <Sheet open={open} onClose={() => setOpen(false)} title={label}>
        {!options.length && <p className={css.sub}>Nothing to choose from.</p>}
        <div role="radiogroup" aria-label={label} className={css.options}>
          {options.map((option) => (
            <button key={JSON.stringify(option.v)} type="button" role="radio" aria-checked={same(option.v, value)} disabled={Boolean(option.absent)}
              data-autofocus={same(option.v, value) || undefined}
              onClick={() => { setOpen(false); haptic('selection'); if (!same(option.v, value)) void run(() => onChange(option.v)); }}>
              <span className={css.texts}>
                <span className={css.title}>{option.label}</span>
                {(option.absent || option.note) && <span className={css.sub}>{option.absent ?? option.note}</span>}
              </span>
              {same(option.v, value) && <IconCheck size={20} stroke={2.4} aria-hidden="true" />}
            </button>
          ))}
        </div>
      </Sheet>
    </>
  );
}

/** Two to five views of one page, side by side. */
export function Segmented<T extends string>({ options, value, onChange, label }: {
  options: { v: T; label: ReactNode; name?: string }[]; value: T; onChange: (value: T) => void; label: string;
}) {
  return (
    <div className={css.segments} role="tablist" aria-label={label}>
      {options.map((option) => (
        <button key={option.v} type="button" role="tab" aria-selected={option.v === value} aria-label={option.name}
          onClick={() => { if (option.v !== value) { haptic('selection'); onChange(option.v); } }}>
          {option.label}
        </button>
      ))}
    </div>
  );
}

export type TextRowProps = {
  label: string; value: string; onSave: (value: string) => unknown; note?: string; placeholder?: string; absent?: string | null;
  mono?: boolean; secret?: boolean; maxLength?: number; inputMode?: 'text' | 'numeric' | 'decimal' | 'url' | 'email';
  /** The word on the button; it stands there while something is not saved. */
  save?: string; unit?: string; menu?: ReactNode;
  /** Whether what stands in the field can be saved; without it everything can. */
  accepts?: (draft: string) => boolean;
};

export function TextRow({ label, value, onSave, note, placeholder, absent, mono, secret, maxLength, inputMode, save = 'Save', unit, menu, accepts }: TextRowProps) {
  const [draft, setDraft] = useState<string | null>(null);
  const id = useId();
  const [busy, run] = useBusy();
  const changed = draft !== null && draft !== value;
  const good = draft === null || !accepts || accepts(draft);
  // What he typed meanwhile stays.
  const store = async () => { if (changed && good && !busy && await run(() => onSave(draft))) setDraft((now) => (now === draft ? null : now)); };
  if (absent) return <Row title={label} absent={absent} />;
  return (
    <form className={css.field} onSubmit={(event) => { event.preventDefault(); void store(); }}>
      <label htmlFor={id}>{label}</label>
      <div className={css.inputs}>
        <input id={id} value={draft ?? value} onChange={(event) => setDraft(event.target.value)} placeholder={placeholder} maxLength={maxLength}
          inputMode={inputMode} type={secret ? 'password' : 'text'} data-mono={mono || undefined} autoComplete="off" autoCapitalize="off"
          autoCorrect="off" spellCheck={false} aria-describedby={note ? `${id}n` : undefined} />
        {unit && <span className={css.unit}>{unit}</span>}
        {(changed || busy) && <Button submit kind="primary" busy={busy} disabled={!good}>{save}</Button>}
        {menu}
      </div>
      {note && <p id={`${id}n`} className={css.sub}>{note}</p>}
    </form>
  );
}
