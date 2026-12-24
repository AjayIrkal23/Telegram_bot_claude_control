import { useEffect, useRef, type MouseEvent, type PointerEvent } from 'react';
import { haptic } from '../../../core/index.ts';

const LONG = 450;
const SLIDES = 10;

/**
 * A finger that stays marks the row; a tap opens it; the right button of a mouse is `onMenu`. An iPhone sends no `contextmenu` for a finger, Android sends one
 * and a click after it, so the finger is timed here and what follows is dropped.
 */
export function useLongPress({ onTap, onLong, onMenu }: { onTap: () => void; onLong: () => void; onMenu: () => void }) {
  const press = useRef({ timer: 0, x: 0, y: 0, long: false, finger: false });
  const stop = () => clearTimeout(press.current.timer);
  useEffect(() => stop, []);
  return {
    onPointerDown: ({ pointerType, clientX: x, clientY: y }: PointerEvent) => {
      stop();
      press.current = { timer: 0, x, y, long: false, finger: pointerType !== 'mouse' };
      if (pointerType !== 'mouse') press.current.timer = window.setTimeout(() => { press.current.long = true; haptic('light'); onLong(); }, LONG);
    },
    onPointerMove: ({ clientX, clientY }: PointerEvent) => { if (Math.hypot(clientX - press.current.x, clientY - press.current.y) > SLIDES) stop(); },
    onPointerUp: stop, onPointerCancel: stop, onPointerLeave: stop,
    onContextMenu: (event: MouseEvent) => { event.preventDefault(); if (!press.current.finger) onMenu(); },
    onClick: () => { if (press.current.long) press.current.long = false; else onTap(); },
  };
}
