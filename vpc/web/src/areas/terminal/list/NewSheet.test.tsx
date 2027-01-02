import { fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { renderArea } from '../../../core/testing.tsx';
import { answers, useFakes } from '../testing/fakes.ts';
import { NewSheet } from './NewSheet.tsx';

beforeEach(() => { useFakes(); });
afterEach(() => { vi.unstubAllGlobals(); });

async function show() {
  const done = vi.fn();
  const { link } = renderArea(<NewSheet root={false} onDone={done} onClose={() => {}} />, { act: answers() });
  const folder = await screen.findByLabelText<HTMLInputElement>('Folder');
  await screen.findAllByText('/etc');
  return {
    done, made: () => link.ran.filter(({ id }) => id === 'term.new').map(({ args }) => args.folder),
    write: (value: string) => fireEvent.change(folder, { target: { value } }),
    /** What a browser does with Enter in a form that has two fields: it presses the form's button, and without one, or while it is off, nothing. */
    enter: () => { const button = folder.form!.querySelector<HTMLButtonElement>('button[type=submit]'); if (button) fireEvent.click(button); },
  };
}

it('opens with Enter, but not for a name that no folder has: that would be a terminal somewhere else', async () => {
  const { done, made, write, enter } = await show();
  write('nowhere');
  enter();
  expect(screen.getByText('No folder of that name')).toBeTruthy();
  expect(made()).toEqual([]);
  write('/var/log');
  enter();
  await waitFor(() => expect(done).toHaveBeenCalledWith('tffffffff'));
  expect(made()).toEqual(['/var/log']);
});

it('writes his home folder as ~ in the folders and in the field', async () => {
  const { made } = await show();
  fireEvent.click(screen.getByText('~/CODE_FILES/rokotoko'));
  expect(screen.getByLabelText<HTMLInputElement>('Folder').value).toBe('~/CODE_FILES/rokotoko');
  fireEvent.click(screen.getByRole('button', { name: 'Open in rokotoko' }));
  await waitFor(() => expect(made()).toEqual(['/home/mercy/CODE_FILES/rokotoko']));
});

it('takes his home folder as the list writes it', async () => {
  const { done, made, write } = await show();
  write('~/CODE_FILES/rokotoko');
  fireEvent.click(screen.getByRole('button', { name: 'Open in rokotoko' }));
  await waitFor(() => expect(done).toHaveBeenCalled());
  write('~');
  fireEvent.click(screen.getByRole('button', { name: 'Open in mercy' }));
  await waitFor(() => expect(made()).toEqual(['/home/mercy/CODE_FILES/rokotoko', '/home/mercy']));
  write('~x');                                                             // the folder of somebody else: the PC knows it, this page does not
  expect(screen.getByText('No folder of that name')).toBeTruthy();
});
