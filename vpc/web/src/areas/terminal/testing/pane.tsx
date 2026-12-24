import { act as settle, waitFor } from '@testing-library/react';
import { expect } from 'vitest';
import { readClient } from '../../../core/telegram/telegram.ts';
import { renderArea, type RenderAreaOptions } from '../../../core/testing.tsx';
import { TerminalPane } from '../pane.tsx';
import { answers, FakeEmulator, FakeWire, row } from './fakes.ts';

/** One terminal that is connected, and what the PC and the emulator say to it. */
export const wire = () => FakeWire.all.at(-1)!;
export const emulator = () => FakeEmulator.all.at(-1)!;
export const flush = () => settle(async () => { await new Promise((done) => { setTimeout(done, 0); }); });

export async function open({ id = 't11111111', acts = {}, ...options }: RenderAreaOptions & { id?: string; acts?: Record<string, unknown>; props?: object } = {}) {
  const view = renderArea(<TerminalPane pc={options.pc ?? 'mercy'} id={id} {...(options as { props?: object }).props} />, {
    topics: { terms: { rows: [row('t11111111', { title: 'build' }), row('t22222222', { title: 'journalctl', root: true })] } }, act: answers(acts), ...options,
  });
  await waitFor(() => expect(FakeWire.all.length).toBeGreaterThan(0));
  await flush();
  await settle(async () => { wire().say({ t: 'ok', id, title: 'build', root: false }); });
  return view;
}
export const state = (more = {}) =>
  settle(async () => { wire().say({ t: 'state', alternate_on: false, mouse: false, command: 'zsh', folder: '/home/mercy/CODE_FILES/face_detect/src', dead: false, status: null, ...more }); });

const own = navigator.userAgent;
export const PHONE = 'Mozilla/5.0 (Linux; Android 16; Pixel 9) Mobile';
export const APPLE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X)';
/** Which device it is; without a value the computer again. */
export const agent = (value = own) => { Object.defineProperty(navigator, 'userAgent', { value, configurable: true }); readClient(); };
