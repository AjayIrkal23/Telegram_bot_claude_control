import { useEffect, useState } from 'react';
import { Loading, Screen, usePc, useSize } from '../../core/index.ts';
import { bring } from './desk/desk.ts';
import { Desk } from './desk/Desk.tsx';
import { replace } from './lib/kept.ts';

/**
 * `[pc, 'terminal']` the list, `[pc, 'terminal', id]` one of them. With the room of a computer both are one page with tabs. It is the same page at every
 * width: a tablet that is turned keeps its open sheet, what he typed, and its connections.
 */
export default function TerminalPage({ rest: [id] }: { rest: string[] }) {
  const pc = usePc();
  const wide = useSize() === 'wide';
  // The frame of the app makes a page anew when its path changes, and with it every connection. So the tabs are not in the path: an address with an id only
  // says which one comes to the front. Only at the beginning, because later there would be something to lose.
  const [asked] = useState(wide && id);
  useEffect(() => { if (asked) { bring(pc.name, asked); replace([pc.name, 'terminal']); } }, []);
  if (asked) return <Loading shape="block" />;
  return <Screen fill><Desk asked={id} wide={wide} /></Screen>;
}
