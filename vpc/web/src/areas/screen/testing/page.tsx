import { act, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, vi } from 'vitest';
import { renderArea, type RenderAreaOptions } from '../../../core/testing.tsx';
import { ScreenPage } from '../ScreenPage.tsx';
import { be, DESK, FakeSocket } from './fakes.ts';

/**
 * The whole page on a phone, with the streams that it opened. A test file that uses it also has to say
 * `vi.mock('./picture/codecs.ts', …)` with `pageState.codecs`, because a mock counts only for the file in which it stands.
 */
export const pageState = { sockets: [] as FakeSocket[], codecs: ['jpeg'] };

export function usePage(): void {
  beforeEach(() => {
    Object.assign(pageState, { sockets: [], codecs: ['jpeg'] });
    vi.stubGlobal('WebSocket', class extends FakeSocket {
      constructor(address: string) {
        super();
        expect(address).toMatch(/^wss:\/\/[\w.-]+\/ws\/screen$/);
        pageState.sockets.push(this);
        queueMicrotask(() => this.open());
      }
    });
    vi.stubGlobal('createImageBitmap', async () => ({ width: 1280, height: 720, close() {} }));
    be('phone');
  });
  afterEach(() => { vi.unstubAllGlobals(); be('computer'); });
}

export const last = (): FakeSocket => pageState.sockets.at(-1)!;
export const button = (name: string | RegExp) => screen.findByRole('button', { name });
export const says = (text: string | RegExp) => screen.findByText(text);
export const tell = (message: Parameters<FakeSocket['say']>[0]) => act(async () => last().say(message));

/** Opens the page; `live`: up to its first picture. */
export async function open(options: RenderAreaOptions = {}, live = true) {
  const view = renderArea(<ScreenPage />, { topics: { monitors: { rows: DESK } }, act: (id) => (id === 'screen.open' ? { ticket: 'T' } : undefined), ...options });
  if (live) {
    await waitFor(() => expect(last()?.readyState).toBe(1));
    await act(async () => { last().picture(1); });
    await waitFor(() => expect(screen.queryByText('Connecting…')).toBeNull());
  }
  return view;
}
/** The monitors that were opened, in order. */
export const opened = (link: { ran: { id: string; args: any }[] }): string[] => link.ran.filter(({ id }) => id === 'screen.open').map(({ args }) => args.monitor);
