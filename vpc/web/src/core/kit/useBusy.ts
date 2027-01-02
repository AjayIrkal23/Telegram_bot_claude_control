import { useEffect, useRef, useState } from 'react';
import { VpcError } from '../net/error.ts';
import { asking, newest } from '../state/overlays.ts';

/**
 * Runs what a control does and says while it works. While the press has led to a question that he has not answered yet, nothing
 * works. Whatever `useAct` throws has been shown to him already, so a control drops it; anything else is a fault of the page and
 * stays visible in the console.
 */
export function useBusy(): [boolean, (work: () => unknown) => Promise<boolean>] {
  const [busy, setBusy] = useState(false);
  const before = useRef(0);
  const asked = asking.use().some((id) => id > before.current);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const run = async (work: () => unknown): Promise<boolean> => {
    before.current = newest();
    try {
      const answer = work();
      if (!(answer instanceof Promise)) return true;
      setBusy(true);
      await answer;
      return true;
    } catch (error) {
      if (!(error instanceof VpcError)) console.error(error);
      return false;
    } finally {
      if (mounted.current) setBusy(false);
    }
  };
  return [busy && !asked, run];
}
