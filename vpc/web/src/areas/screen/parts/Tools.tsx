import { IconClipboard, IconCommand, IconDots, IconHandGrab, IconKeyboard } from '@tabler/icons-react';
import { haptic, isPhone } from '../../../core/index.ts';
import css from './bars.module.css';

export type SheetName = 'fingers' | 'clipboard' | 'monitors' | 'keys' | 'more';
export type ToolsProps = {
  onKeyboard: () => void; onSheet: (sheet: SheetName) => void;
  /** Holds the left button of the mouse, so that one finger drags for as long as he likes. A tap also lets go. */
  drags: boolean; onDrag: () => void;
  /** The PC takes no input now: nothing to type for, and nothing to hold. */
  held: boolean;
  /** Icons alone, in the bar of a phone on its side. */
  small?: boolean;
};

/**
 * At the thumb. A tap on one of them must not take the keyboard away from the field, and [Keyboard] has to reach the field inside the tap, or no phone
 * opens its keys.
 */
export function Tools({ onKeyboard, onSheet, drags, onDrag, held, small }: ToolsProps) {
  const tools = [
    { label: 'Keyboard', icon: IconKeyboard, run: onKeyboard, fingers: true, off: held },
    { label: 'Clipboard', icon: IconClipboard, run: () => onSheet('clipboard') },
    { label: 'Drag', icon: IconHandGrab, run: onDrag, fingers: true, pressed: drags, off: held },
    { label: 'Keys', icon: IconCommand, run: () => onSheet('keys') },
    { label: 'More', icon: IconDots, run: () => onSheet('more') },
  ];
  return (
    <div className={css.tools} role="toolbar" aria-label="Controls" data-small={small || undefined} onPointerDown={(event) => event.preventDefault()}>
      {tools.filter(({ fingers }) => isPhone || !fingers).map(({ label, icon: Icon, run, pressed, off }) => (
        <button key={label} type="button" aria-label={small ? label : undefined} title={small ? label : undefined} aria-pressed={pressed} disabled={off}
          onClick={() => { haptic('light'); run(); }}>
          <Icon size={22} stroke={1.8} aria-hidden="true" />
          {!small && <span>{label}</span>}
        </button>
      ))}
    </div>
  );
}
