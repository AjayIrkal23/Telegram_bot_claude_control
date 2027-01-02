import { act, fireEvent, screen, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { replace } from '../state/nav.ts';
import { renderApp, sayYes } from '../testing.tsx';
import type { Job } from '../types/wire.ts';
import { auditText } from './auditText.ts';

const ACTIVITY = ['mercy', 'settings', 'activity'];
const row = (seq: number, unit: string) => ({ seq, ts: 1_900_000_000 + seq, device: 'a', label: 'Ajay\'s phone', ev: 'act', detail: { act: 'svc.system', args: { unit, op: 'stop' } } });
const click = (name: string) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const job = { id: 'j1', title: 'Copy 3 films', kind: 'files.copy', state: 'running', progress: 0.4, line: '', started: 1_900_000_000, root: false };

afterEach(() => { replace([]); vi.restoreAllMocks(); });

test('earlier lines that could not be read are said beside those that stand there, and asked for again', async () => {
  let broken = true;
  renderApp(ACTIVITY, {
    act: (id, args) => {
      if (id !== 'vpc.audit') return true;
      if (args.before && broken) throw new VpcError('failed', 'The log of June cannot be read.');
      return args.before ? { more: false, rows: [row(1, 'cron.service')] } : { more: true, rows: [row(9, 'ssh.service')] };
    },
  });
  expect(await screen.findByText(/ssh\.service/)).toBeTruthy();
  await click('Show earlier');
  expect(await screen.findByText('The log of June cannot be read.')).toBeTruthy();
  expect(screen.getByText(/ssh\.service/)).toBeTruthy();
  broken = false;
  await click('Show earlier');
  expect(await screen.findByText(/cron\.service/)).toBeTruthy();
  expect(screen.queryByText('The log of June cannot be read.')).toBeNull();
});

test('what a PC works on is hidden with the rest when it locks', async () => {
  const { link } = renderApp(ACTIVITY, { topics: { jobs: { rows: [job] } }, act: () => ({ more: false, rows: [] }) });
  expect(await screen.findByText('Copy 3 films')).toBeTruthy();
  await act(async () => { link.set({ unlocked: false }); });
  expect(screen.queryByText('Copy 3 films')).toBeNull();
});

test('a running copy that he taps on Home stands on the page that opens, and can be stopped there, also before the list of jobs has come', async () => {
  const { link } = renderApp([], { act: () => ({ more: false, rows: [] }) });
  await act(async () => { link.set({ jobs: [job as Job] }); });
  await act(async () => { fireEvent.click(within(screen.getByRole('region', { name: 'Running' })).getByRole('button')); });
  expect(screen.getByRole('progressbar', { name: 'Copy 3 films' })).toBeTruthy();
  await act(async () => { link.tell('jobs', { rows: [job] }); });
  expect(screen.getAllByText('Copy 3 films')).toHaveLength(1);
  await click('Cancel');
  await sayYes();
  expect(link.ran).toContainEqual(expect.objectContaining({ id: 'job.cancel', args: { id: 'j1' } }));
});

test('two lines that say the same are told apart by their PC on Home', async () => {
  vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1440);
  renderApp([], { act: (id) => (id === 'vpc.audit' ? { more: false, rows: [row(1, 'cron.service')] } : true) });
  const list = within(await screen.findByRole('region', { name: 'Activity' }));
  expect((await list.findAllByRole('button')).map((one) => one.querySelector('small')?.textContent)).toEqual(['mercy', 'girni']);
  expect(list.getAllByRole('button').map((one) => one.getAttribute('title'))).toEqual([
    'Start or stop a system service · cron.service, stop · mercy', 'Start or stop a system service · cron.service, stop · girni',
  ]);
});

test('a long title of a job is cut in the middle in the strip, so that its ending is still read', async () => {
  const { link } = renderApp(['mercy', 'settings']);
  await act(async () => { link.set({ jobs: [{ ...job, title: 'Copy holiday films to the disk of girni' } as Job] }); });
  const strip = screen.getByRole('button', { name: /on mercy/ });
  expect(strip.querySelector('[data-word]')!.lastElementChild!.textContent).toBe('he disk of girni');
});

const said = (ev: string, detail: Record<string, unknown>) => {
  const { title, what } = auditText({ seq: 1, ts: 1, device: 'd', label: null, ev, detail }, new Map());
  return [title, what];
};

test('a line of the log is in words, never in the codes and ids that the PC writes', () => {
  expect(said('auth', { door: 'tg', platform: 'android' })).toEqual(['Connected', 'Telegram, Android']);
  expect(said('auth', { door: 'tg', platform: 'tdesktop' })).toEqual(['Connected', 'Telegram, computer']);
  expect(said('auth', { door: 'web', platform: 'browser' })).toEqual(['Connected', 'browser']);
  expect(said('unlock', { by: 'pin' })).toEqual(['Unlocked', 'PIN']);
  expect(said('unlock', { by: 'bio' })).toEqual(['Unlocked', 'fingerprint']);
  expect(said('unlock_fail', { by: 'pin', count: 3 })).toEqual(['Wrong PIN or passkey', 'PIN, 3 times']);
  expect(said('unlock_fail', { by: 'pin', count: 1 })).toEqual(['Wrong PIN or passkey', 'PIN']);
  expect(said('unlock_fail', { code: 'wrong_token' })).toEqual(['Wrong PIN or passkey', 'fingerprint not known']);
  expect(said('lock', { reason: 'idle' })).toEqual(['Locked', 'not used for a while']);
  expect(said('lock', { reason: 'expired' })).toEqual(['Locked', 'its time was over']);
  expect(said('auth_fail', { what: 'auth', why: 'unknown_device' })).toEqual(['Connection refused', 'device not known']);
  expect(said('auth_fail', { what: 'pair', why: 'wrong code, 2 tries left', more: 7 })).toEqual(['Connection refused', 'wrong code, 2 tries left, and 7 more']);
  expect(said('remove', { device: '9f2c1a', label: 'Chrome on Windows', why: 'removed in the app' })).toEqual(['Device removed', 'Chrome on Windows, removed in the app']);
  expect(said('web_approve', { device: '9f2c1a', browser: 'Chrome on Windows' })).toEqual(['Browser connected', 'Chrome on Windows']);
  expect(said('web_deny', { req: 'a81b' })).toEqual(['Browser refused', '']);
  expect(said('pair', { label: 'Ajay\'s phone', platform: 'ios', by: 'code' })).toEqual(['New device paired', 'Ajay\'s phone, iPhone or iPad']);
  expect(said('start', { code: 'changed' })).toEqual(['Docketrun Assist started', 'its code changed']);
  expect(said('login', { browser: 'Chrome on Windows' })).toEqual(['Signed in with the password', 'Chrome on Windows']);
  expect(said('login_fail', { code: 'wrong_login' })).toEqual(['Sign-in refused', 'wrong name or password']);
});

test('what an action was given stays as it was given', () => {
  expect(said('use', { act: 'x', args: { name: 'web', device: 'AA:BB', count: 4 } })[1]).toBe('web, AA:BB, 4');
});
