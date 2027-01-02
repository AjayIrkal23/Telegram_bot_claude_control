import { act as settle, fireEvent, screen, within } from '@testing-library/react';
import { beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { startNav } from '../../core/state/nav.ts';
import { renderApp } from '../../core/testing.tsx';
import { forgetPlaces } from './hooks/usePlaces.ts';
import area from './index.tsx';
import { diskOf, HOME } from './testing/disk.ts';

beforeAll(() => startNav([]));
beforeEach(() => { localStorage.clear(); forgetPlaces(); });

const bot = (username: string) => ({ id: 1, username, state: 'ok' });
/** The sheet of one file, with what is at the other PC of his. */
async function sheetWith(peer: string) {
  renderApp(['mercy', 'files'], { areas: [area], caps: { chat: true }, act: diskOf({ '/home/mercy': HOME }).answer, topics: { pcs: { bot: bot('mercybot'), peers: [{ name: 'girni', bot: bot(peer) }] } } });
  fireEvent.click(await screen.findByRole('checkbox', { name: 'Select report.pdf' }, { timeout: 5000 }));
  fireEvent.click(screen.getByRole('button', { name: 'More' }));
  return within(await screen.findByRole('dialog'));
}

describe('send to chat', () => {
  it('names the chat in which the files arrive when his PCs have more than one bot', async () => {
    const sheet = await sheetWith('girnibot');
    expect(await sheet.findByRole('button', { name: 'Send to chat · @mercybot' })).toBeTruthy();
  }, 20_000);

  it('says no name when they share one', async () => {
    const sheet = await sheetWith('mercybot');
    await sheet.findByRole('button', { name: 'Send to chat' });
    await settle(async () => new Promise((done) => setTimeout(done, 200)));             // the list of the PCs has arrived by now
    expect(sheet.getByRole('button', { name: /^Send to chat/ }).textContent).toBe('Send to chat');
  }, 20_000);
});
