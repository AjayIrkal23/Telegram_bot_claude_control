import { useEffect, useRef, useState } from 'react';

const LOW = 480;                      // px: a phone on its side has no room for the bars of the app
const TURNED = 60;
const KEYBOARD = 120;                 // less than that is a bar of the browser that comes and goes

export type Shape = { sideways: boolean; low: boolean };
const look = (): Shape => ({ sideways: window.innerWidth > window.innerHeight, low: window.innerWidth > window.innerHeight && window.innerHeight < LOW });

/**
 * How the window stands. The phone's keyboard makes it low and wide, which is no turning: while it is open the shape stays. `closed` is called when the
 * keyboard went away without the field losing it, as Android's own way back does, or when the phone was turned.
 */
export function useShape(keyboard: boolean, closed: () => void): Shape {
  const [shape, setShape] = useState(look);
  const end = useRef(closed);
  end.current = closed;
  useEffect(() => {
    const view = window.visualViewport;
    const width = window.innerWidth;
    let least = Infinity;
    const measure = () => {
      if (keyboard) {
        const height = view?.height ?? window.innerHeight;
        least = Math.min(least, height);
        if (height - least > KEYBOARD || Math.abs(window.innerWidth - width) > TURNED) end.current();
        return;
      }
      const next = look();
      setShape((old) => (old.sideways === next.sideways && old.low === next.low ? old : next));
    };
    measure();
    window.addEventListener('resize', measure);
    view?.addEventListener('resize', measure);
    return () => {
      window.removeEventListener('resize', measure);
      view?.removeEventListener('resize', measure);
    };
  }, [keyboard]);
  return shape;
}
