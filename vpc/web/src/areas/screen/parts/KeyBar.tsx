import { IconArrowDown, IconArrowLeft, IconArrowRight, IconArrowUp, IconKeyboardHide } from '@tabler/icons-react';
import { useState, type ComponentProps } from 'react';
import { KeyRow, PcBadge, usePc } from '../../../core/index.ts';
import type { LatchKey } from '../input/latch.ts';
import type { InputState, Stage } from '../stage.ts';
import { useKeyNames } from '../words.ts';
import css from './keys.module.css';

type Keys = ComponentProps<typeof KeyRow>['keys'];
const MORE = 'more';

/** Above the phone's keyboard: what it does not have. Nothing here takes the focus, so the keyboard stays. */
export function KeyBar({ stage, input }: { stage: Stage | null; input: InputState }) {
  const names = useKeyNames();
  const pc = usePc();
  const [more, setMore] = useState(false);
  const latch = (id: LatchKey, label: string) => ({ id, label, latched: input.latch[id] ?? (false as const) });
  const arrow = (id: string, name: string, icon: Keys[number]['icon']) => ({ id, label: name, name, icon, repeat: true });
  const row: Keys = [
    { id: 'Escape', label: 'Esc' }, { id: 'Tab', label: 'Tab' },
    latch('ControlLeft', 'Ctrl'), latch('AltLeft', 'Alt'), latch('MetaLeft', names.superKey), latch('ShiftLeft', 'Shift'),
    arrow('ArrowLeft', 'Left', IconArrowLeft), arrow('ArrowUp', 'Up', IconArrowUp), arrow('ArrowDown', 'Down', IconArrowDown), arrow('ArrowRight', 'Right', IconArrowRight),
    { id: MORE, label: '…', name: more ? 'Fewer keys' : 'More keys', latched: more ? 'locked' : false },
  ];
  const press = (id: string) => {
    if (id === MORE) setMore(!more);
    else if (stage?.hands.looks) return;                             // the PC would not hear of it, and Ctrl stand here as held
    else if (row.find((key) => key.id === id)?.latched !== undefined) stage?.hands.latch.tap(id as LatchKey);
    else stage?.hands.tap(id);
  };
  const others = [...names.combos, ...names.more];
  return (
    <div className={css.keyBar}>
      {more && (
        <KeyRow label="More keys" keys={others.map(({ id, label }) => ({ id, label }))} onKey={(id) => {
          const { code, mods } = others.find((one) => one.id === id)!;
          stage?.hands.tap(code, mods);
        }} />
      )}
      {/* A tap beside a key, also on the sign, must not close the keyboard. */}
      <div className={css.keyLine} onMouseDown={(event) => event.preventDefault()}>
        <KeyRow keys={row} onKey={press} />
        {/* The header is covered while the keyboard is open: here he sees into which PC he types. */}
        <span className={css.pc} title={pc.name}><PcBadge pc={pc} size={20} /><b data-cut>{pc.name}</b></span>
        <button type="button" className={css.hide} aria-label="Close the keyboard" onPointerDown={(event) => event.preventDefault()} onClick={() => stage?.blur()}>
          <IconKeyboardHide size={22} stroke={1.8} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}
