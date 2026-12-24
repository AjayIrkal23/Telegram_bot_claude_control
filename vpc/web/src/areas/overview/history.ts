import { useEffect, useState } from 'react';

const KEPT = 60;

/** The values of the last minute: one for every new reading while the page is open. Old (stale) readings add nothing. */
export function useHistory<T>(data: T | null, stale: boolean, pick: (value: T) => number): number[] {
  const [past, setPast] = useState<number[]>([]);
  useEffect(() => {
    if (data && !stale) setPast((values) => [...values, pick(data)].slice(-KEPT));
    // `pick` is a new function at every render; a new reading is a new `data`.
  }, [data]);
  return past;
}
