import { act, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { go } from '../../core/state/nav.ts';
import { answered, button, clean, kept, open, opened, page, press, reads, seen } from './testing.ts';
import { askedText, sayYes } from '../../core/testing.tsx';

clean();
const given = { code: 'AB12-CD34', url: 'https://github.com/login/device' };
const pending = { state: 'pending', user: null, screen: '' };
const begin = async () => { await press(/^(Log in anew|New code|Log in)$/); await sayYes(); await answered(); };

it('shows the code, opens GitHub, and changes when the code is entered', async () => {
  let end = (_: object) => {};
  let user = 'old';
  const written = vi.fn(async () => {});
  Object.defineProperty(navigator, 'clipboard', { value: { writeText: written }, configurable: true });
  const it = open('github', { acts: { 'claude.account': () => ({ claude: null, github: user }), 'github.login': given, 'github.result': () => new Promise((done) => { end = done; }) } });
  expect(await reads('old')).toBeTruthy();
  await press('Log in anew');
  expect(await askedText()).toBe('Log mercy in to GitHub anew? The present login stays until the new one works.');
  await sayYes();
  await answered();
  expect(await reads('AB12-CD34')).toBeTruthy();
  expect(seen().getByText('It runs out in 15 minutes. This page changes when you have entered it.')).toBeTruthy();
  await press('Copy');
  expect(written).toHaveBeenCalledWith('AB12-CD34');
  await press('Open GitHub');
  expect(opened).toHaveBeenCalledWith(given.url, '_blank', 'noopener');
  expect(it.ran('github.result')).toEqual([{ code: 'AB12-CD34' }]);
  user = 'octo';
  await act(async () => { end({ state: 'ok', user: 'octo', screen: '' }); });
  expect(await reads('octo')).toBeTruthy();
  expect(screen.queryByText('AB12-CD34')).toBeNull();
  expect(it.ran('claude.account')).toHaveLength(2);
  expect(kept()).not.toContain('AB12');
  Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
});

it('says that the code ran out, after 15 minutes of asking', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const it = open('github', { acts: { 'github.login': given, 'github.result': pending } });
  await begin();
  await act(async () => { await vi.advanceTimersByTimeAsync(14 * 60_000 - 5000); });
  expect(seen().getByText(/^It runs out in [12] minutes?\./)).toBeTruthy();
  await act(async () => { await vi.advanceTimersByTimeAsync(70_000); });
  expect(seen().getByText('The code ran out.')).toBeTruthy();
  const asked = it.ran('github.result').length;
  await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
  expect(it.ran('github.result')).toHaveLength(asked);
  expect(button('New code')).toBeTruthy();
});

it('waits on while the PC is away for a moment', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let away = true;
  open('github', { acts: { 'github.login': given, 'github.result': () => { if (away) throw new VpcError('offline', 'mercy is not connected.'); return { state: 'ok', user: 'octo', screen: '' }; } } });
  await begin();
  expect(seen().getByText('AB12-CD34')).toBeTruthy();
  away = false;
  await act(async () => { await vi.advanceTimersByTimeAsync(5100); });
  expect(await reads('octo')).toBeTruthy();
  expect(page()).not.toContain('is not connected');
});

// `gone` is also what the PC answers after its restart, when no other login took the place of this one.
it.each([['failed', 'That did not work.', 'access_denied'], ['gone', 'This login is over: it has ended, or a newer one took its place.', '']])('says %s', async (state, says, shows) => {
  open('github', { acts: { 'github.login': given, 'github.result': { state, user: null, screen: shows } } });
  await begin();
  expect(await reads(says)).toBeTruthy();
  if (shows) expect(seen().getByText(shows)).toBeTruthy();
  expect(seen().getByText('AjayIrkal23')).toBeTruthy();           // the old login still holds
  expect(button('New code')).toBeTruthy();
});

it('stops asking when he leaves, and goes on with the same code when he comes back', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const it = open('github', { acts: { 'github.login': given, 'github.result': pending } });
  await begin();
  await act(async () => { go(['mercy', 'settings', 'claude']); });
  const asked = it.ran('github.result').length;
  await act(async () => { await vi.advanceTimersByTimeAsync(20_000); });
  expect(it.ran('github.result')).toHaveLength(asked);
  await act(async () => { go(['mercy', 'settings', 'claude', 'github']); });
  expect(await reads('AB12-CD34')).toBeTruthy();
  expect(it.ran('github.result').length).toBeGreaterThan(asked);
});

it('does not call a login too old that he finished on GitHub when he comes back after a quarter of an hour, and waits for a PC that is away', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const wait = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  let answer = (): object => pending;
  open('github', { acts: { 'github.login': given, 'github.result': () => answer() } });
  await begin();
  await act(async () => { go(['mercy', 'settings', 'claude']); });
  await wait(20 * 60_000);
  answer = () => { throw new VpcError('offline', 'mercy is not connected.'); };
  await act(async () => { go(['mercy', 'settings', 'claude', 'github']); });
  await wait(1000);
  expect(seen().getByText('It has run out. mercy has not said yet whether you entered it in time.')).toBeTruthy();
  answer = () => { throw new VpcError('locked', 'mercy is locked.'); };
  await wait(5100);
  answer = () => ({ state: 'ok', user: 'octo', screen: '' });
  await wait(5100);
  expect(await reads('octo')).toBeTruthy();
  expect(page()).not.toContain('The code ran out.');
});

it('does not say for ever who has logged in here: later the PC says who it is', async () => {
  let user = 'old';
  open('github', { acts: { 'claude.account': () => ({ claude: null, github: user }), 'github.login': given, 'github.result': { state: 'ok', user: 'octo', screen: '' } } });
  await reads('old');
  await begin();
  await reads('octo');
  user = 'third';                                     // meanwhile in the chat
  await act(async () => { go(['mercy', 'overview']); });
  await act(async () => { go(['mercy', 'settings', 'claude', 'github']); });
  expect(await reads('third')).toBeTruthy();
  expect(seen().queryByText('octo')).toBeNull();
});

it('asks again when GitHub was silent, and shows what came in place of a code', async () => {
  const it = open('github', { acts: { 'claude.account': { claude: null, github: null }, 'github.login': () => { throw new VpcError('failed', 'GitHub gave no code.', { screen: 'error connecting' }); } } });
  expect(await reads('GitHub did not answer.')).toBeTruthy();
  await press('Ask again');
  expect(it.ran('claude.account')).toHaveLength(2);
  await begin();
  expect(await reads('GitHub gave no code.')).toBeTruthy();
  expect(seen().getByText('error connecting')).toBeTruthy();
});
