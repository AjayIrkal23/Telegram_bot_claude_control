import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { setPref } from '../../core/index.ts';
import { startNav } from '../../core/state/nav.ts';
import { renderApp } from '../../core/testing.tsx';
import { forgetPlaces } from './hooks/usePlaces.ts';
import area from './index.tsx';
import { BOTH } from './lib/pane.ts';
import { diskOf, HOME } from './testing/disk.ts';

/** From three PCs the second half has a switch for the PC that it shows (ui-shell 7.2). */
beforeAll(() => startNav([]));
beforeEach(() => { localStorage.clear(); forgetPlaces(); vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 1440); setPref(BOTH, true); });
afterEach(() => vi.restoreAllMocks());

const open = () => renderApp(['mercy', 'files'], { areas: [area], more: ['terra'], act: diskOf({ '/home/mercy': HOME }).answer });
const which = () => screen.findByRole('button', { name: /^This half shows/ }, { timeout: 5000 });
const shown = async () => (await which()).closest('[data-pc]')!.getAttribute('data-pc');
const sheet = () => within(screen.getAllByRole('dialog').at(-1)!);

describe('both halves with three PCs', () => {
  it('shows one of the others, lets him switch, and keeps the one that he used last', async () => {
    const first = open();
    expect(await shown()).toBe('girni');
    await settle(async () => { fireEvent.click(await which()); });
    await settle(async () => { fireEvent.click(sheet().getByRole('radio', { name: 'terra' })); });
    await waitFor(async () => expect(await shown()).toBe('terra'));
    first.unmount();
    open();
    await waitFor(async () => expect(await shown()).toBe('terra'));
  }, 20_000);

  it('does not call them both', async () => {
    open();
    await which();
    await settle(async () => { fireEvent.click(screen.getAllByRole('button', { name: 'More about this folder' })[0]); });
    expect(sheet().getByRole('switch', { name: 'Two PCs side by side' })).toBeTruthy();
    expect(sheet().queryByRole('switch', { name: 'Both PCs side by side' })).toBeNull();
  }, 20_000);
});
