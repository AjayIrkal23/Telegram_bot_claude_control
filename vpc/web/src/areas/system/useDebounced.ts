import { useEffect, useState } from 'react';

/** `value` once it has stood still for `ms`: a search box asks the PC when he pauses, not at every letter. */
export function useDebounced<T>(value: T, ms = 300): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return settled;
}
