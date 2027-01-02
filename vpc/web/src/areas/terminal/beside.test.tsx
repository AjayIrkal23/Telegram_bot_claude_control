import { act as settle, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../core/testing.tsx';
import area from './index.tsx';
import { answers, FakeEmulator, row, useFakes } from './testing/fakes.ts';

vi.mock('./emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));

beforeEach(() => {
  useFakes();
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1440);
});
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it('leaves the keyboard on a control of the terminal beside when he moves to it with the keys', async () => {
  renderApp(['mercy', 'terminal', 't1'], {
    areas: [area], topics: { terms: { rows: [row('t1', { title: 'build' }), row('t2', { title: 'notes' })] }, claude: { rows: [] } }, act: answers(),
  });
  await screen.findAllByRole('tab', {}, { timeout: 5000 });
  await settle(async () => { await new Promise((done) => { setTimeout(done, 0); }); });
  fireEvent.click(screen.getByRole('button', { name: 'Split' }));          // with two terminals the other one comes beside
  await waitFor(() => expect(FakeEmulator.all).toHaveLength(2));
  const [, beside] = FakeEmulator.all;
  await settle(async () => screen.getAllByRole('button', { name: 'More' })[1].focus());
  expect(beside.focused).toBe(0);                                          // the terminal did not take it from the button
});
