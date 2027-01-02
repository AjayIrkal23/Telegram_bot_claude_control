import { act, waitFor } from '@testing-library/react';
import { expect, test } from 'vitest';
import { currentPath, go } from './state/nav.ts';
import { renderApp } from './testing.tsx';

test('in a test of the whole app the way back of the browser goes to the page before', async () => {
  renderApp(['mercy', 'overview']);
  await act(async () => { go(['mercy', 'settings']); });
  await act(async () => { history.back(); });
  await waitFor(() => expect(currentPath()).toEqual(['mercy', 'overview']));
});
