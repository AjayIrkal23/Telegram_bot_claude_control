// The history moves only as far as it has to: not away from a command that is in view, and back to the left edge without a word to find.
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { History } from './history/History.tsx';
import { answers, useFakes } from './testing/fakes.ts';
import type { TermState } from './types/term.ts';

beforeEach(() => { useFakes(); });
afterEach(() => { vi.unstubAllGlobals(); });

const WAITS: TermState = { alternate_on: false, mouse: false, command: 'bash', folder: '/home/mercy', dead: false, status: null };
/** 1,000 lines with a prompt at 599, at 609 and at the end. */
const TEXT = Array.from({ length: 999 }, (_, i) => (i === 599 || i === 609 ? 'mercy@mercy:~$ make' : `line ${i}`)).concat('mercy@mercy:~$').join('\n');
const show = () => renderArea(<History id="t1" root={false} title="build" state={WAITS} finding={false} onClose={() => {}} />, { act: answers({ 'term.history': { text: TEXT } }) });
const button = (name: string) => screen.getByRole('button', { name }) as HTMLButtonElement;

it('leaves the text where it is while the command after is in view', async () => {
  show();
  await waitFor(() => expect(button('Command before').disabled).toBe(false));
  const list = screen.getByRole('log');
  Object.defineProperties(list, { scrollHeight: { value: 18_000 }, clientHeight: { value: 600 } });
  list.scrollTop = 590 * 18;                                              // a row counts 18 px here, so both are in view
  fireEvent.scroll(list);
  fireEvent.click(button('Command after'));
  fireEvent.click(button('Command after'));
  expect(list.scrollTop).toBe(590 * 18);
  fireEvent.click(button('Command after'));
  expect(list.scrollTop).toBe(999 * 18 - 300);                            // the next one is further down: into the middle
});

it('goes back to the left edge when the word is taken out of the field', async () => {
  show();
  await screen.findByText('line 1');
  const list = screen.getByRole('log');
  const field = screen.getByLabelText('Find in build');
  fireEvent.change(field, { target: { value: 'no such word' } });
  list.scrollLeft = 200;
  fireEvent.change(field, { target: { value: '' } });
  expect(list.scrollLeft).toBe(0);
});
