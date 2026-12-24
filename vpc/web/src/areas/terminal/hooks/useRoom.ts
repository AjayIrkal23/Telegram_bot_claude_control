import { useEffect, useRef, useState } from 'react';

const LOW = 480;                        // px: a phone on its side has no room for the bars of the app
const KEYBOARD = 120;                   // less than that is a bar of the browser that comes and goes

/** A phone that lies on its side. `closed`: its keyboard has gone without the field losing the focus, as Android's way back does. */
export function useRoom(touch: boolean, typing: boolean, closed: () => void): { low: boolean } {
  const look = () => touch && window.innerWidth > window.innerHeight && window.innerHeight < LOW;
  const [low, setLow] = useState(look);
  const end = useRef(closed);
  end.current = closed;
  useEffect(() => {
    if (!touch) return undefined;
    const view = window.visualViewport;
    let least = Infinity;
    const measure = () => {
      const height = view?.height ?? window.innerHeight;
      // While a keyboard is open the window is low and wide, which is no turning.
      if (!typing) { setLow(look()); return; }
      least = Math.min(least, height);
      if (height - least > KEYBOARD) { least = Infinity; end.current(); }
    };
    measure();
    const target: EventTarget = view ?? window;
    target.addEventListener('resize', measure);
    return () => target.removeEventListener('resize', measure);
  }, [touch, typing]);
  return { low };
}
