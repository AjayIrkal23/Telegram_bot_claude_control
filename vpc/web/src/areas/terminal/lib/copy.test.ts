import { afterEach, expect, it, vi } from 'vitest';
import { toasts } from '../../../core/state/overlays.ts';
import { copyText } from './copy.ts';

afterEach(() => { vi.unstubAllGlobals(); toasts.set([]); });
const clipboard = (writeText: () => Promise<void>) => vi.stubGlobal('navigator', { clipboard: { writeText } });
const said = () => toasts.get().map(({ text }) => text);

it('answers true when the clipboard of the device took the text, by either way', async () => {
  clipboard(() => Promise.resolve());
  expect(await copyText('a')).toBe(true);
  clipboard(() => Promise.reject(new Error('denied')));
  document.execCommand = vi.fn(() => true);                        // through a field
  expect(await copyText('a', 'Copied by a field.')).toBe(true);
  expect(said()).toEqual(['Copied.', 'Copied by a field.']);
});

it('answers false when it did not, and says the words of the one who asked', async () => {
  clipboard(() => Promise.reject(new Error('denied')));
  document.execCommand = vi.fn(() => false);
  expect(await copyText('a', 'Copied.', 'Nothing was cut.')).toBe(false);
  expect(await copyText('')).toBe(false);
  expect(said()).toEqual(['Nothing was cut.', 'Nothing is selected.']);
});
