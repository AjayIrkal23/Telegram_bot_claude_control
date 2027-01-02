/** The typed PIN that waits for one more try is forgotten after two minutes, and at once on "Lock everything". */
import { act, fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { expect, inject, test, vi } from 'vitest';
import { forgetTypedPins } from './forget.ts';
import { NewPin } from './NewPin.tsx';

const pc = inject('registry').pcs[0];
const SAYS = 'mercy is busy, so no PIN was set. Tap Set PIN to try again.';

/** The PC says no to the first send, as the unlock sheet hands that on. */
function Asked() {
  const [refused, setRefused] = useState<string | null>(null);
  return <NewPin pc={pc} refused={refused} onDone={() => setRefused(SAYS)} />;
}

const type = () => { for (const key of [...'246813', 'Enter']) fireEvent.keyDown(window, { key }); };
const refusedOnce = () => { render(<Asked />); type(); type(); expect(screen.getByRole('alert').textContent).toBe(SAYS); };
const forgotten = () => {
  expect(screen.queryByRole('button', { name: 'Set PIN' })).toBeNull();
  expect(screen.getByRole('alert').textContent).toBe('No PIN was set. Type it again.');
};

test('the kept PIN is forgotten 120 seconds after it was typed', () => {
  vi.useFakeTimers();
  refusedOnce();
  act(() => { vi.advanceTimersByTime(119_000); });
  expect(screen.getByRole('button', { name: 'Set PIN' })).toBeTruthy();
  act(() => { vi.advanceTimersByTime(2_000); });
  forgotten();
});

test('"Lock everything" forgets it at once', () => {
  refusedOnce();
  act(() => forgetTypedPins());
  forgotten();
});
