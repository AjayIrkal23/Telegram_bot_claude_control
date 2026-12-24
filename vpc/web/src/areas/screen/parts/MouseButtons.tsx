import { useEffect, useRef } from 'react';
import { useLeftHanded } from '../hooks/useLeftHanded.ts';
import type { Stage } from '../stage.ts';
import css from './bars.module.css';

const BUTTONS = [{ button: 0, name: 'Left' }, { button: 2, name: 'Right' }];

/** The two buttons at the foot of the mouse area. They change places on a PC for the left hand, as they do on its mouse. */
export function MouseButtons({ stage }: { stage: Stage | null }) {
  const swapped = useLeftHanded();
  return (
    <div className={css.mouse} role="group" aria-label="Mouse buttons">
      {(swapped ? BUTTONS.toReversed() : BUTTONS).map(({ button, name }) => <MouseButton key={button} stage={stage} button={button} name={name} />)}
    </div>
  );
}

function MouseButton({ stage, button, name }: { stage: Stage | null; button: number; name: string }) {
  const own = useRef<HTMLButtonElement>(null);
  useEffect(() => stage?.bindButton(own.current!, button), [stage, button]);
  return <button ref={own} type="button" aria-label={`${name} mouse button`}>{name}</button>;
}
