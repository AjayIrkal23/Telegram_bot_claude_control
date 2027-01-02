import { useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import type { IconType } from '../types/area.ts';
import { holdSwipes } from '../telegram/guards.ts';
import css from './fields.module.css';
import { Row } from './Rows.tsx';
import { useBusy } from './useBusy.ts';

export type SliderRowProps = {
  label: string; value: number; min: number; max: number; step?: number;
  /** Called when he lets go; with `live` also while he drags, at most every 150 ms. */
  onChange: (value: number) => unknown;
  live?: boolean; format?: (value: number) => string; unit?: string;
  /** A place that means something, as 100 % where more is possible. */
  mark?: number;
  note?: string; absent?: string | null; disabled?: boolean; end?: ReactNode;
  /** Not drawn: the label says what it is. */
  icon?: IconType;
};

const LIVE_MS = 150;

export function SliderRow({ label, value, min, max, step = 1, onChange, live, format, unit = '', mark, note, absent, disabled, end }: SliderRowProps) {
  const id = useId();
  const [draft, setDraft] = useState<number | null>(null);
  const [, run] = useBusy();
  const last = useRef(0);
  const release = useRef<(() => void) | null>(null);
  const sent = useRef<number | null>(null);
  const moved = useRef<{ value: number; done: Promise<unknown> } | null>(null);        // what `live` has said last
  const shown = draft ?? value;
  useEffect(() => () => release.current?.(), []);
  if (absent) return <Row title={label} absent={absent} />;
  // Let go and then left (blur) while the PC still works, or said already while he moved: the same value goes once.
  const commit = async () => {
    if (draft === null || draft === sent.current) return;
    sent.current = draft;
    const said = moved.current;
    moved.current = null;
    await (said?.value === draft ? said.done : run(() => onChange(draft)));
    if (sent.current === draft) sent.current = null;
    setDraft((now) => (now === draft ? null : now));
  };
  const drag = (next: number) => {
    setDraft(next);
    if (live && Date.now() - last.current > LIVE_MS) {
      last.current = Date.now();
      moved.current = { value: next, done: run(() => onChange(next)) };
    }
  };
  const share = max > min ? (shown - min) / (max - min) : 0;
  // Telegram closes the app when a finger drags down; not while one drags a slider.
  const letGo = () => { release.current?.(); release.current = null; };
  return (
    <div className={css.field}>
      <div className={css.level}>
        <label htmlFor={id}>{label}</label>
        <div className={css.much}>
          <div className={css.slider} style={{ '--at': `${share * 100}%`, '--mark': mark === undefined ? 0 : (mark - min) / (max - min) } as CSSProperties}>
            <input id={id} type="range" min={min} max={max} step={step} value={shown} disabled={disabled}
              aria-valuetext={format ? format(shown) : undefined} onChange={(event) => drag(Number(event.target.value))}
              // A cancel means the browser took the finger to scroll: the value he did not mean is dropped.
              onPointerDown={() => { release.current ??= holdSwipes(); }} onPointerCancel={() => { letGo(); setDraft(null); }}
              onPointerUp={() => { letGo(); void commit(); }}
              onKeyUp={() => void commit()} onBlur={() => void commit()} />
            {mark !== undefined && <span className={css.mark} aria-hidden="true" />}
          </div>
          <span className={css.number}>{format ? format(shown) : `${Number(shown.toFixed(2))}${unit && ` ${unit}`}`}</span>
          {end}
        </div>
      </div>
      {note && <p className={css.sub}>{note}</p>}
    </div>
  );
}
