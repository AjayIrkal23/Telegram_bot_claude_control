import { IconSearch, IconX } from '@tabler/icons-react';
import { useEffect, useRef, type Ref } from 'react';
import { Button } from './Button.tsx';
import css from './search.module.css';

export type SearchFieldProps = {
  value: string; onChange: (value: string) => void; placeholder: string; autoFocus?: boolean; onSubmit?: () => void; ref?: Ref<HTMLInputElement>;
  /** What the field is called where the placeholder is only a short word. */
  label?: string;
};

export function SearchField({ value, onChange, placeholder, label = placeholder, autoFocus, onSubmit, ref }: SearchFieldProps) {
  const own = useRef<HTMLInputElement>(null);
  useEffect(() => { if (autoFocus) own.current?.focus(); }, [autoFocus]);
  return (
    <form role="search" className={css.search} onSubmit={(event) => { event.preventDefault(); onSubmit?.(); }}>
      <IconSearch size={20} stroke={1.8} aria-hidden="true" />
      <input type="search" enterKeyHint="search" value={value} placeholder={placeholder} aria-label={label} autoComplete="off"
        autoCapitalize="off" autoCorrect="off" spellCheck={false} onChange={(event) => onChange(event.target.value)}
        ref={(element) => { own.current = element; if (typeof ref === 'function') ref(element); else if (ref) ref.current = element; }} />
      {value && <Button kind="plain" icon={IconX} label="Clear" onClick={() => { onChange(''); own.current?.focus(); }} />}
    </form>
  );
}
