import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import type { ReactElement } from 'react';
import { expect, test } from 'vitest';
import { Sheet } from '../kit/Sheet.tsx';
import { VpcError } from '../net/error.ts';
import { go } from '../state/nav.ts';
import { renderArea, typePin } from '../testing.tsx';
import type { LiveChange } from '../types/wire.ts';
import { ChangeBar } from './ChangeBar.tsx';

const change = (over: Partial<LiveChange>): LiveChange => ({
  id: 'c1', kind: 'rev', what: 'DNS of Home', net: false, seconds_left: 31, state: 'pending', keep_act: 'change.keep', endsAt: Date.now() + 31_000, ...over,
});
const count = change({ id: 'c2', kind: 'count', what: 'Restart', keep_act: undefined, undo_act: 'power.cancel', seconds_left: 900, endsAt: Date.now() + 900_000 });
const click = (name: string) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const locked = (one: LiveChange) => {
  const { link } = renderArea(<div />, { unlocked: false });
  act(() => link.set({ changes: [one] }));
  return link;
};

test.each([['Cancel', count, 'power.cancel'], ['Go back', change({}), 'change.undo']] as const)('"%s" on a PC that has locked itself unlocks it first', async (name, one, id) => {
  const link = locked(one);
  await click(name);
  expect(await screen.findByText('The PIN of mercy')).toBeTruthy();
  expect(link.ran).toEqual([]);
  await typePin();
  await waitFor(() => expect(link.ran.map((ran) => ran.id)).toEqual([id]));
});

test.each([{}, { kind: 'timed' as const }])('while a change is applied the note names the PC: %j', async (over) => {
  const { link } = renderArea(<div />);
  act(() => { go(['mercy']); link.set({ changes: [change({ ...over, state: 'applying' })] }); });      // on home a timed one stands in the column of its PC
  expect(screen.getByText('Applying on mercy: DNS of Home')).toBeTruthy();
});

test.each(['Keep on mercy', 'Go back'])('he closes the unlock sheet of "%s": nothing failed, so nothing is said', async (name) => {
  const link = locked(change({}));
  await click(name);
  await screen.findByText('The PIN of mercy');
  await click('Close');
  await waitFor(() => expect(document.querySelector('dialog')).toBeNull());
  expect(screen.queryByText('That did not work.')).toBeNull();
  expect(link.ran).toEqual([]);
});

test('a change that waits stands in the sheet that lies on top, where it can be pressed, and in the page again after it', async () => {
  const [lower, upper] = ['The network', 'The question'].map((title) => <Sheet key={title} open onClose={() => {}} title={title} pc="mercy">text</Sheet>);
  const { link, rerender } = renderArea(<div />, { act: () => true });
  const where = () => screen.getByRole('button', { name: 'Keep on mercy', hidden: true }).closest('dialog')?.getAttribute('aria-labelledby') ?? null;
  const titled = () => document.getElementById(where() ?? '')?.textContent;
  const show = (...sheets: ReactElement[]) => act(async () => { rerender(<><ChangeBar />{sheets}</>); });
  act(() => link.set({ changes: [change({})] }));
  expect(where()).toBeNull();
  await show(lower);
  expect(titled()).toBe('The network');
  await show(lower, upper);
  expect(titled()).toBe('The question');
  fireEvent.click(screen.getByRole('button', { name: 'Keep on mercy', hidden: true }));
  await waitFor(() => expect(link.ran.map((ran) => ran.id)).toEqual(['change.keep']));
  await show();
  expect(where()).toBeNull();
});

test('Keep of a network change after an unlock still opens the new socket that it needs', async () => {
  const sent: string[] = [];
  const { link } = renderArea(<div />, { unlocked: false, act: (id) => { sent.push(id); if (sent.length === 1) throw new VpcError('refused', 'Only a new connection may keep this.'); return true; } });
  link.reopen = () => { link.set({ state: 'connecting' }); setTimeout(() => link.set({ state: 'ready' }), 5); };
  act(() => link.set({ changes: [change({ net: true, keep_act: 'change.keep_root' })] }));
  await click('Keep on mercy');
  await typePin();
  await waitFor(() => expect(sent).toEqual(['change.keep_root', 'change.keep_root']));
  expect(screen.queryByText('Only a new connection may keep this.')).toBeNull();
});

test('what was off for some minutes is over; only what waited for Keep "went back, nothing changed"', async () => {
  const { link } = renderArea(<div />);
  act(() => link.emit({ type: 'change', change: change({ kind: 'timed', what: 'Wi-Fi off', state: 'reverted' }) }));
  expect(screen.getByText('Over: Wi-Fi off')).toBeTruthy();
  expect(screen.queryByText('Went back, nothing changed')).toBeNull();
  act(() => link.emit({ type: 'change', change: change({ state: 'reverted' }) }));
  expect(screen.getByText('Went back, nothing changed')).toBeTruthy();
});
