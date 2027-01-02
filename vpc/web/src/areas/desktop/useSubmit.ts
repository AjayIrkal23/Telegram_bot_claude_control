import type { FormEvent } from 'react';
import { useBusy } from '../../core/kit/useBusy.ts';

/** A form with the guard that a `Button` has for its own `onClick`: a second tap or Enter while the PC answers would send the same twice. */
export function useSubmit(work: () => Promise<unknown>): { busy: boolean; onSubmit: (event: FormEvent) => void } {
  const [busy, run] = useBusy();
  return { busy, onSubmit: (event) => { event.preventDefault(); if (!busy) void run(work); } };
}
