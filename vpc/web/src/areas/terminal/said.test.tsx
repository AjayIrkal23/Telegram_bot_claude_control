// What a terminal says of itself: the question before one that has ended goes, and folders as he writes them.
import { act as settle, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { askedText, renderArea, sayYes } from '../../core/testing.tsx';
import { Chooser } from './desk/Chooser.tsx';
import { List, saysOf } from './list/List.tsx';
import { answers, FakeEmulator, row, useFakes } from './testing/fakes.ts';
import { open, wire } from './testing/pane.tsx';

vi.mock('./emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));
beforeEach(() => { useFakes(); });
afterEach(() => { vi.unstubAllGlobals(); });

it('asks of one that has ended what really happens, with the verb of its row', async () => {
  const { link } = await open();
  await settle(async () => wire().say({ t: 'exit', status: 0 }));
  fireEvent.click(screen.getByRole('button', { name: 'More' }));
  fireEvent.click(await screen.findByText('Take it away'));
  expect(await askedText()).toBe('Take build away on mercy? Nothing runs in it any more, its text goes.');
  await sayYes();
  await waitFor(() => expect(link.ran.at(-1)).toMatchObject({ id: 'term.close', args: { id: 't11111111' } }));
});

it('writes ~ for his home folder, and breaks a long line before a dot, never inside a time', () => {
  const line = saysOf(row('t1', { command: 'node', folder: '/home/mercy/x' }), '/home/mercy');
  expect(line).toBe('node ·\u00a0~/x ·\u00a0opened\u00a012\u00a0min\u00a0ago');
});

it('writes ~ in the chooser of a split', async () => {
  renderArea(<Chooser pc="mercy" not={null} locked={false} onChoose={() => {}} onClose={() => {}} />, { topics: { terms: { rows: [row('t1')] } }, act: answers() });
  expect(await screen.findByText('~/CODE_FILES/face_detect')).toBeTruthy();
});

it('writes ~ in the row Code of a terminal, once the folders were read', async () => {
  const list = renderArea(<List rows={[]} error={null} again={() => {}} stale={false} onOpen={() => {}} onNew={() => {}} />, { act: answers() });
  await screen.findByText('Open again');
  list.unmount();
  await open({ areas: [{ id: 'code', tab: 'files', title: 'Code', icon: () => null, order: 1, Page: () => null }] });
  fireEvent.click(screen.getByRole('button', { name: 'More' }));
  expect(await screen.findByText('~/CODE_FILES/face_detect')).toBeTruthy();
});
