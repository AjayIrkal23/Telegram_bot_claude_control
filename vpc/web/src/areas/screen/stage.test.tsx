import { act, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { DESK } from './testing/fakes.ts';
import { last, open, pageState, usePage } from './testing/page.tsx';

vi.mock('./picture/codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => pageState.codecs }));
usePage();
afterEach(() => localStorage.clear());

test('a monitor that is given another resolution is asked for in all of it', async () => {
  localStorage.setItem('vpc-screen:mercy', JSON.stringify({ quality: 'sharp' }));
  const { link } = await open();
  await act(async () => link.tell('monitors', { rows: DESK.map((one) => ({ ...one, w: 3840, h: 2160 })) }));
  await waitFor(() => expect(last().sent).toContainEqual(expect.objectContaining({ t: 'rate', maxw: 3840 })));
  expect(pageState.sockets).toHaveLength(1);
});
