// A read that goes on in the background may fail, and then the page says so instead of showing nothing, or what is not so.
import { act, fireEvent, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import { bars } from '../overview/testing/late.tsx';
import { CommandSheet } from './commands/CommandSheet.tsx';
import { List } from './list/List.tsx';
import { NewSheet } from './list/NewSheet.tsx';
import { Notice } from './parts/Notice.tsx';
import { answers, FOLDERS, useFakes } from './testing/fakes.ts';
import type { LineState } from './types/term.ts';

afterEach(() => { vi.unstubAllGlobals(); });

/** The first `failures` reads of the folders fail. */
function folders(failures = 1) {
  useFakes();
  let asked = 0;
  return answers({ 'term.folders': () => { asked += 1; if (asked <= failures) throw new VpcError('failed', 'The disk does not answer.'); return FOLDERS; } });
}

it('says in the list that the folders could not be read, and reads them again when he asks', async () => {
  renderArea(<List rows={[]} error={null} again={() => {}} stale={false} onOpen={() => {}} onNew={() => {}} />, { act: folders() });
  expect((await screen.findByRole('alert')).textContent).toContain('The folders of mercy could not be read.');
  expect(screen.getByText('The disk does not answer.')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect(await screen.findByText('Open again')).toBeTruthy();
  expect(screen.getByText('~/CODE_FILES/face_detect')).toBeTruthy();       // as the rows above write a folder
  expect(screen.queryByText(/could not be read/)).toBeNull();
});

it('does not say of a new terminal that there is no such folder while the folders cannot be read', async () => {
  renderArea(<NewSheet root={false} onDone={() => {}} onClose={() => {}} />, { act: folders() });
  expect((await screen.findByRole('alert')).textContent).toContain('The folders of mercy could not be read.');
  expect(screen.queryByText('No folder of that name')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect((await screen.findAllByText('/etc')).length).toBeGreaterThan(0);
});

it('says why a terminal does not open, in the words of the PC, and tries again when he asks', async () => {
  const again = vi.fn();
  const line: LineState = { phase: 'away', title: '', state: null, status: null, why: 'tmux is not installed.' };
  const { rerender } = renderArea(<Notice line={line} first onAgain={again} onGone={() => {}} />);
  expect((await screen.findByRole('alert')).textContent).toBe('tmux is not installed.');
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect(again).toHaveBeenCalledOnce();
  rerender(<Notice line={line} first={false} onAgain={again} onGone={() => {}} />);
  expect(await screen.findByText('tmux is not installed. What you type now is not sent.')).toBeTruthy();
});

it('says above the list of a PC that went away that it does not answer, and tries again when he asks', async () => {
  const { link } = renderArea(<List rows={[]} error={null} again={() => {}} stale={false} onOpen={() => {}} onNew={() => {}} />, { act: folders(0) });
  await act(async () => link.set({ state: 'offline' }));
  expect(screen.getByText(/^mercy does not answer/)).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Try now' })).toBeTruthy();
});

it('waits for no picture of a terminal whose PC does not answer', async () => {
  const { link } = renderArea(<Notice line={{ phase: 'connecting', title: '', state: null, status: null }} first onAgain={() => {}} onGone={() => {}} />);
  expect(await bars()).toHaveLength(1);
  await act(async () => link.set({ state: 'offline' }));
  expect(screen.getByText('mercy does not answer.')).toBeTruthy();
  expect(await bars()).toEqual([]);
});

it('says of the commands that they are those of this folder alone when the projects cannot be read', async () => {
  renderArea(<CommandSheet folder="/home/mercy/CODE_FILES/face_detect/src" line="" setLine={() => {}} onRun={() => {}} onClose={() => {}} />, { act: folders() });
  expect(await screen.findByText(/could not be read, so these are the commands of this folder alone/)).toBeTruthy();
  expect(await screen.findByText('No commands saved for src.')).toBeTruthy();
});
