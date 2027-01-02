/** How an answer of a PC is shown: the first PIN that was stored, a restart that did not happen, a question that names something with a hyphen. */
import { act, screen, waitFor } from '@testing-library/react';
import { expect, test } from 'vitest';
import { VpcError } from '../net/error.ts';
import { toasts } from '../state/overlays.ts';
import { holdToConfirm, renderArea, typePin } from '../testing.tsx';
import { askHold } from './ask.tsx';
import { runAct } from './runAct.tsx';
import { requestUnlock } from './unlock.tsx';

const said = () => toasts.get().map(({ text }) => text);

test('a name with a hyphen in the title of a question is not broken there', () => {
  const { link } = renderArea(<div />);
  act(() => { void askHold(link.pc, { title: 'Stop ppl-backend?', does: 'Stop it', text: '' }); });
  expect(screen.getByRole('heading').textContent).toBe('Stop ppl-\u2060backend?');
});

test('a PIN that was stored while the unlock failed: no word of "no PIN", the sheet turns into the one that unlocks', async () => {
  const { link } = renderArea(<div />, { unlocked: false });
  act(() => link.set({ pinSet: false }));
  link.setPin = async () => {
    link.set({ pinSet: true });
    throw new VpcError('busy', 'Something else was running.', { pinStored: true });
  };
  act(() => { void requestUnlock(link); });
  await typePin();
  await typePin();
  expect(said()).toEqual(['The PIN of mercy is set. Unlock it with it.']);
  expect(screen.getByRole('heading', { name: 'Unlock mercy' })).toBeTruthy();
  expect(document.body.textContent).not.toContain('no PIN was set');
});

test.each([
  ['power.reboot', 'failed', 'That did not work.', 'mercy did not restart. Try again.'],
  ['power.off', 'busy', 'apt is at work and must not be cut off. Try again when it is done.',
    'mercy was not switched off. apt is at work and must not be cut off. Try again when it is done.'],
  ['power.reboot', 'offline', 'The connection to mercy ended before it answered.', 'The connection to mercy ended before it answered.'],
])('%s that mercy answers with %s', async (id, code, msg, says) => {
  const { link } = renderArea(<div />, { act: (ran) => { if (ran === id) throw new VpcError(code, msg); return { running: [], users: [] }; },
    switches: { danger_minutes: 5 } });
  act(() => { runAct(link, id, { delay_min: 0 }, { before: 'Do it?' }).catch(() => {}); });
  await holdToConfirm();
  await waitFor(() => expect(said()).toEqual([says]));
});
