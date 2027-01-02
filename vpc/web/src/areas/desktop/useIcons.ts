import { useEffect, useState } from 'react';
import { useAct, useSession, type VpcError } from '../../core/index.ts';

const AT_ONCE = 50;
/** `apps.icons` for the ids that are not yet known, a few at a time. Kept for as long as the page is open. */
export function useIcons(ids: string[]): Record<string, string> {
  const act = useAct();
  const { unlocked } = useSession();
  const [found, setFound] = useState<Record<string, string>>({});
  const [asked] = useState(() => new Set<string>());
  const wanted = ids.filter((id) => id.endsWith('.desktop') && !asked.has(id)).slice(0, AT_ONCE);
  useEffect(() => {
    if (!unlocked || !wanted.length) return;
    wanted.forEach((id) => asked.add(id));
    act('apps.icons', { ids: wanted }, { quiet: true }).then(
      (answer: Record<string, string>) => setFound((old) => ({ ...old, ...answer })),
      // Lost with the connection: the page is drawn anew when that comes back, and asks again. Another failure would only repeat itself.
      (reason: VpcError) => { if (reason.code === 'offline') wanted.forEach((id) => asked.delete(id)); });
  });
  return found;
}

/** A picture of an app; a letter while it is not there. */
export const letter = (name: string): string => (name.match(/[\p{L}\p{N}]/u)?.[0] ?? '?').toUpperCase();
