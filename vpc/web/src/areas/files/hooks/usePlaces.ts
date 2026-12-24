import { useEffect, useState } from 'react';
import { useAct, usePc, useSession, type VpcError } from '../../../core/index.ts';
import type { Place } from '../types/files.ts';

/** `chat`: the folders into which files from the chat may go. */
type Known = { rows: Place[]; chat: string[]; at: number };
/** They hardly ever change, and every page of this area shows them: an answer is good for a minute, and stands until the next one is there. */
const known = new Map<string, Known>();
const GOOD = 60_000;
export const forgetPlaces = (): void => known.clear();
/** His home folder on a PC, as far as somebody has asked for it. */
export const homeOf = (pc: string): string | undefined => known.get(pc)?.rows.find(({ id }) => id === 'home')?.path;

export function usePlaces(): {
  places: Place[] | null; home: string | undefined; error: VpcError | null; retry: () => void;
  chat: string[]; setChat: (folders: string[]) => void;
} {
  const { name } = usePc();
  const act = useAct();
  const { unlocked, state } = useSession();
  const [now, setNow] = useState<Known | null>(known.get(name) ?? null);
  const [error, setError] = useState<VpcError | null>(null);
  const [round, setRound] = useState(0);
  const keep = (next: Known) => { known.set(name, next); setNow(next); };
  useEffect(() => {
    const last = known.get(name);
    if (!unlocked || state !== 'ready' || (last && Date.now() - last.at < GOOD)) return undefined;
    let over = false;
    act('files.places', {}, { quiet: true }).then(({ rows, chat = [] }: { rows: Place[]; chat?: string[] }) => {
      const next = { rows, chat, at: Date.now() };
      known.set(name, next);
      if (!over) { setNow(next); setError(null); }
    }, (failed: VpcError) => { if (!over) setError(failed); });
    return () => { over = true; };
  }, [act, name, unlocked, state, round]);
  const places = now?.rows ?? null;
  return {
    places, home: places?.find(({ id }) => id === 'home')?.path, error, retry: () => setRound(round + 1),
    chat: now?.chat ?? [], setChat: (chat) => { if (now) keep({ ...now, chat }); },
  };
}
