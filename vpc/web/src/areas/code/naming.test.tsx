import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { AT, FakeDisk, PROJECT } from './testing/disk.ts';
import { openPage, useLayout, type Opened } from './testing/page.tsx';
import { closeDesks } from './work/desk.ts';

/** The sheet that asks for a name, and the lock that comes while he types into it. */
beforeEach(() => { useLayout(); });
afterEach(() => { closeDesks(); vi.restoreAllMocks(); });

const ONE = () => new FakeDisk({ [AT]: 'one\n' });
const click = (name: string) => settle(async () => { fireEvent.click(screen.getAllByRole('button', { name })[0]); });
const field = () => screen.queryByLabelText('Name, in face_detect') as HTMLInputElement | null;
const newFile = async () => {
  await screen.findByRole('button', { name: 'More for face_detect' });
  await click('More for face_detect');
  await settle(async () => { fireEvent.click(screen.getByText('New file here')); });
};
/** 15 minutes without a touch; he closes the sheet that asks for the unlock, and unlocks later. */
const locked = async (view: Opened) => {
  await settle(async () => { view.link.set({ unlocked: false, unlockedUntil: null }); view.link.emit({ type: 'locked', reason: 'idle' }); });
  const asks = await waitFor(() => {
    const all = [...document.querySelectorAll<HTMLElement>('dialog[open]')];
    if (all.length !== 1 || 'closing' in all[0].dataset) throw new Error('nobody asks');
    return within(all[0]);
  });
  await settle(async () => { fireEvent.click(asks.getByRole('button', { name: 'Close' })); });
};
const unlock = (view: Opened) => settle(async () => view.link.set({ unlocked: true }));

it('the name that he was typing for a new file is there again after the unlock, and his next key does not take it away', async () => {
  const view = await openPage({ disk: ONE() });
  await newFile();
  fireEvent.change(field()!, { target: { value: 'second_cam' } });
  await locked(view);
  expect(field()).toBeNull();                                             // names of the PC stand behind the unlock
  await unlock(view);
  await waitFor(() => expect(field()?.value).toBe('second_cam'));
  expect([field()!.selectionStart, field()!.selectionEnd]).toEqual([10, 10]);
  await click('Create');
  await waitFor(() => expect(view.desk.active?.path).toBe(`${PROJECT.root}/second_cam`));
});

it('a sheet for a name that he has closed does not come back after a lock', async () => {
  const view = await openPage({ disk: ONE() });
  await newFile();
  fireEvent.change(field()!, { target: { value: 'second.py' } });
  await click('Close');
  await locked(view);
  await unlock(view);
  await waitFor(() => expect(screen.getByRole('tree')).toBeTruthy());
  expect(field()).toBeNull();
});
