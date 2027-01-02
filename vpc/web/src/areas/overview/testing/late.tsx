import { act, screen } from '@testing-library/react';
import { useRef, type ReactNode } from 'react';
import { useLinkState } from '../../../core/index.ts';

/** For a test: the page is opened when the PC has gone already (`renderArea(<Late>…</Late>)`, then `link.set({ state: 'offline' })`). */
export function Late({ children }: { children: ReactNode }) {
  const gone = useRef(false);
  if (useLinkState().state === 'offline') gone.current = true;
  return gone.current && children;
}

/** The bars that something still waits behind. `Loading` draws them after 150 ms only, so a look at once would never find them. */
export async function bars(): Promise<HTMLElement[]> {
  await act(() => new Promise((done) => { setTimeout(done, 200); }));
  return screen.queryAllByRole('status', { name: /^Loading/ });
}
