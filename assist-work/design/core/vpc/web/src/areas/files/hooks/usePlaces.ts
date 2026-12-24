import { useEffect, useState } from 'react';
import { useAct, usePc, useSession, type VpcError } from '../../../core/index.ts';
import type { Place } from '../types/files.ts';

/** They hardly ever change, and every page of this area shows them: an answer is good for a minute, and stands until the next one is there. */
const known = new Map<string, { rows: Place[]; at: number }>();
const GOOD = 60_000;
export const forgetPlaces = (): void => known.clear();

export function usePlaces(): { places: Place[] | null; home: string | undefined; error: VpcError | null; retry: () => void } {
  const { name } = usePc();
  const act = useAct();
  const { unlocked, state } = useSession();
  const [places, setPlaces] = useState<Place[] | null>(known.get(name)?.rows ?? null);
  const [error, setError] = useState<VpcError | null>(null);
  const [round, setRound] = useState(0);
  useEffect(() => {
    const last = known.get(name);
    if (!unlocked || state !== 'ready' || (last && Date.now() - last.at < GOOD)) return undefined;
    let over = false;
    act('files.places', {}, { quiet: true }).then(({ rows }: { rows: Place[] }) => {
      known.set(name, { rows, at: Date.now() });
      if (!over) { setPlaces(rows); setError(null); }
    }, (failed: VpcError) => { if (!over) setError(failed); });
    return () => { over = true; };
  }, [act, name, unlocked, state, round]);
  return { places, home: places?.find(({ id }) => id === 'home')?.path, error, retry: () => setRound(round + 1) };
}
