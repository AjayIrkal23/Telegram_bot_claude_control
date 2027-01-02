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
    const now = () => view?.height ?? window.innerHeight;
    let [least, wide] = [Infinity, 0];
    const measure = () => {
      // While a keyboard is open the window is low and wide, which is no turning.
      if (!typing) { setLow(look()); return; }
      if (window.innerWidth !== wide) [least, wide] = [Infinity, window.innerWidth];           // turned: another height, and the keyboard is still open
      least = Math.min(least, now());
      if (now() - least > KEYBOARD) { least = Infinity; end.current(); }
    };
    // On in another field: what grew before that is the keyboard of the field he has left.
    const anew = () => { least = now(); };
    measure();
    const target: EventTarget = view ?? window;
    target.addEventListener('resize', measure);
    document.addEventListener('focusin', anew);
    return () => {
      target.removeEventListener('resize', measure);
      document.removeEventListener('focusin', anew);
    };
  }, [touch, typing]);
  return { low };
}
