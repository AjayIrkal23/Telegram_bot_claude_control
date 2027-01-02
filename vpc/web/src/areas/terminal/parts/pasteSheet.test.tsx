import { act, cleanup, fireEvent, screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { VpcError } from '../../../core/index.ts';
import { renderArea } from '../../../core/testing.tsx';
import { agent, PHONE } from '../testing/pane.tsx';
import { PasteSheet } from './PasteSheet.tsx';

/** The paste field on a slow line: what is pasted runs in a shell, so it may go once only. */
async function sheet(given: string) {
  let answer!: { yes: () => void; no: () => void };
  const onPaste = vi.fn(() => new Promise<void>((yes, no) => { answer = { yes, no: () => no(new VpcError('offline', 'not now')) }; }));
  const onClose = vi.fn();
  renderArea(<PasteSheet given={given} title="build" onPaste={onPaste} onClose={onClose} />, {});
  const field = await screen.findByLabelText('Text to paste');
  const enter = (repeat = false) => fireEvent.keyDown(field, { key: 'Enter', ctrlKey: true, repeat });
  return { onPaste, onClose, enter, answer: (how: 'yes' | 'no') => act(async () => { answer[how](); }) };
}

test('a held key, a second press and the button send nothing while the first paste is on its way; after a refusal he can press again', async () => {
  const { onPaste, onClose, enter, answer } = await sheet('rm -r build\nmake\n');
  enter();
  enter(true);
  enter();
  fireEvent.click(screen.getByRole('button', { name: 'Paste 2 lines' }));
  expect(onPaste).toHaveBeenCalledTimes(1);
  await answer('no');
  expect(onClose).not.toHaveBeenCalled();
  enter(true);                                             // the key that is still held is no new press
  expect(onPaste).toHaveBeenCalledTimes(1);
  enter();
  expect(onPaste).toHaveBeenCalledTimes(2);
  await answer('yes');
  expect(onClose).toHaveBeenCalledTimes(1);
});

test('an empty field tells a phone how to paste, and a computer, which has nothing to hold, only where', async () => {
  await sheet('');
  expect(screen.getByLabelText<HTMLTextAreaElement>('Text to paste').placeholder).toBe('Paste here');
  cleanup();
  agent(PHONE);
  await sheet('');
  expect(screen.getByLabelText<HTMLTextAreaElement>('Text to paste').placeholder).toBe('Hold here and choose Paste');
  agent();
});

test('the key pastes no more than the button does: nothing over a million characters', async () => {
  const { onPaste, enter } = await sheet('a'.repeat(1_000_001));
  enter();
  expect(onPaste).not.toHaveBeenCalled();
});
