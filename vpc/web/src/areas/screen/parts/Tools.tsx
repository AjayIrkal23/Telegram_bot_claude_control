import { IconClipboard, IconCommand, IconDots, IconHandGrab, IconKeyboard } from '@tabler/icons-react';
import { haptic, isPhone } from '../../../core/index.ts';
import css from './bars.module.css';

export type SheetName = 'fingers' | 'clipboard' | 'monitors' | 'keys' | 'more';
export type ToolsProps = {
  onKeyboard: () => void; onSheet: (sheet: SheetName) => void;
  /** Holds the left button of the mouse, so that one finger drags for as long as he likes. A tap also lets go. */
  drags: boolean; onDrag: () => void;
  /** Icons alone, in the bar of a phone on its side. */
  small?: boolean;
};

/**
 * At the thumb. A tap on one of them must not take the keyboard away from the field, and [Keyboard] has to reach the field inside the tap, or no phone
 * opens its keys.
 */
export function Tools({ onKeyboard, onSheet, drags, onDrag, small }: ToolsProps) {
  const tools = [
    { label: 'Keyboard', icon: IconKeyboard, run: onKeyboard, fingers: true },
    { label: 'Clipboard', icon: IconClipboard, run: () => onSheet('clipboard') },
    { label: 'Drag', icon: IconHandGrab, run: onDrag, fingers: true, pressed: drags },
    { label: 'Keys', icon: IconCommand, run: () => onSheet('keys') },
    { label: 'More', icon: IconDots, run: () => onSheet('more') },
  ];
  return (
    <div className={css.tools} role="toolbar" aria-label="Controls" data-small={small || undefined} onPointerDown={(event) => event.preventDefault()}>
      {tools.filter(({ fingers }) => isPhone || !fingers).map(({ label, icon: Icon, run, pressed }) => (
        <button key={label} type="button" aria-label={small ? label : undefined} title={small ? label : undefined} aria-pressed={pressed}
          onClick={() => { haptic('light'); run(); }}>
          <Icon size={22} stroke={1.8} aria-hidden="true" />
          {!small && <span>{label}</span>}
        </button>
      ))}
    </div>
  );
}
