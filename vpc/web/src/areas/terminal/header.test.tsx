// A long name of a terminal keeps its ending, which is what tells two of them apart.
import { expect, it } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { Bar } from './parts/Bar.tsx';
import type { LineState } from './types/term.ts';

const line: LineState = { phase: 'open', title: '', state: null, status: null };

it('cuts a long title in the middle', () => {
  const view = renderArea(<Bar line={line} title="claude for the holiday films of girni" root={false} marked={false} onHistory={() => {}} onMore={() => {}} />);
  expect(view.container.querySelector('[data-word]')!.lastElementChild!.textContent).toBe('y films of girni');
});
