import { act, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import protocol from '../../../../common/protocol.py?raw';
import { replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';
import { auditText } from './auditText.ts';

const row = (seq: number, unit: string) => ({ seq, ts: 1_900_000_000 + seq, device: 'a', label: 'Ajay\'s phone', ev: 'act', detail: { act: 'svc.system', args: { unit, op: 'stop' } } });
const answer = (id: string) => (id === 'vpc.audit' ? { more: false, rows: [row(1, 'cron.service')] } : true);
const asked = (link: { ran: { id: string }[] }) => link.ran.filter(({ id }) => id === 'vpc.audit').length;

beforeEach(() => { vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1440); });
afterEach(() => { replace([]); vi.restoreAllMocks(); });

test('the page Activity asks for the unlock before it reads the log, and forgets the log when the PC locks', async () => {
  const { link } = renderApp(['mercy', 'settings', 'activity'], { act: answer, unlocked: false });
  expect(await screen.findByRole('heading', { name: 'Unlock mercy' })).toBeTruthy();
  expect(screen.getByText('mercy is locked.')).toBeTruthy();
  expect(asked(link)).toBe(0);
  await act(async () => { link.set({ unlocked: true }); });
  expect(await screen.findByText(/cron\.service/)).toBeTruthy();
  expect(asked(link)).toBe(1);
  await act(async () => { link.set({ unlocked: false }); });
  expect(screen.queryByText(/cron\.service/)).toBeNull();
  expect(screen.getByText('mercy is locked.')).toBeTruthy();
});

test('the page Activity says that a talk with the room started, how long it was and how it ended', async () => {
  const rows = [{ ...row(2, ''), ev: 'talk_close', detail: { seconds: 133, why: 'ended_here' } }, { ...row(1, ''), ev: 'talk_open', detail: {} }];
  renderApp(['mercy', 'settings', 'activity'], { act: (id) => (id === 'vpc.audit' ? { more: false, rows } : true), unlocked: true });
  expect(await screen.findByText('Talk ended')).toBeTruthy();
  expect(screen.getByText("2:13, ended at the PC · Ajay's phone")).toBeTruthy();
  expect(screen.getByText('Talk started')).toBeTruthy();
});

test('each reason for the end of a talk has its short word, and his own end needs none', () => {
  const what = (why: string) => auditText({ seq: 1, ts: 1, device: 'd', label: null, ev: 'talk_close', detail: { seconds: 5, why } }, new Map()).what;
  expect(['ended', 'moved', 'ended_here', 'device', 'no_tone', 'no_notice', 'paused', 'lost', 'quiet', 'failed'].map(what)).toEqual([
    '0:05', '0:05, went on over a new line', '0:05, ended at the PC', '0:05, device unplugged', '0:05, no tone', '0:05, no notice',
    '0:05, app in the background', '0:05, line lost', '0:05, not touched for 15 minutes', '0:05, failed']);
});

test('an action whose signature did not hold has no name to show', () => {
  const said = auditText({ seq: 1, ts: 1, device: 'd', label: null, ev: 'act_fail', detail: { act: '?', args: {}, code: 'refused' } }, new Map());
  expect([said.title, said.what]).toEqual(['An action', 'refused']);
});

test('the count line of what the log left out says its number, also where the line it counts is an action', () => {
  const said = (ev: string, detail: Record<string, unknown>) => auditText({ seq: 1, ts: 1, device: null, label: null, ev, detail }, new Map());
  // As vpc/root/audit.py:sweep writes it: `use` keeps {act, args}, every other event is {more}.
  expect(['act', 'act_fail'].map((ev) => said(ev, { more: 12 }).what)).toEqual(['and 12 more', 'and 12 more']);
  expect(said('use', { act: '?', args: { left_out: '12 more were left out' } })).toMatchObject({ title: 'An action', what: '12 more were left out' });
  expect(said('use', { more: 3 }).what).toBe('and 3 more');
  expect(said('lock', { more: 2 }).what).toBe('and 2 more');
  // Also an event that is said in words of its own: twelve refused joinings are not one.
  expect(said('join_try', { more: 12 }).what).toBe('and 12 more');
});

test('a passkey that was added or refused, and a pass that had run out, are said in words', () => {
  const said = (ev: string, detail: Record<string, unknown>) => auditText({ seq: 1, ts: 1, device: 'd', label: null, ev, detail }, new Map());
  expect(said('act', { act: 'passkey_register', args: {} })).toMatchObject({ title: 'Passkey added', what: '', failed: false });
  expect(said('act_fail', { act: 'passkey_register', args: {}, code: 'wrong_pin' })).toMatchObject({ title: 'Passkey refused', what: 'wrong PIN', failed: true });
  expect(said('unlock_fail', { code: 'pass_refused' }).what).toBe('sign in again at the other PC');
});

test('the log names no code of the contracts bare', () => {
  const codes = [...protocol.match(/^CODES = \(([^)]*)\)/m)![1].matchAll(/"(\w+)"/g)].map(([, code]) => code);
  expect(codes.length).toBeGreaterThan(20);
  // Beside those of 5.5: what the log of a PC gets from the service that runs as root.
  const all = [...codes, 'unknown_device', 'bad_signature', 'bad_init_data', 'not_owner', 'door_closed', 'revoked', 'void'];
  const what = (ev: string, detail: Record<string, unknown>) => auditText({ seq: 1, ts: 1, device: 'd', label: null, ev, detail }, new Map()).what;
  expect(all.filter((code) => !['refused', 'failed'].includes(code) && what('unlock_fail', { code }) === code)).toEqual([]);
  expect([what('join_try', { code: 'void' }), what('auth_fail', { what: 'auth', why: 'login_held' })]).toEqual(['invitation no longer valid', 'held since "Not me"']);
});

test('a PC that was given a new name says which name it had', () => {
  expect(auditText({ seq: 1, ts: 1, device: 'd', label: null, ev: 'pc_name', detail: { name: 'attic', was: 'girni', host: 'girni.example.in' } }, new Map()))
    .toMatchObject({ title: 'A PC has a new name', what: 'girni is attic now' });
});

test('on Home a locked PC says one word in the list, and the other one its log', async () => {
  const { links } = renderApp([], { act: answer, unlocked: false });
  const list = () => within(screen.getByRole('region', { name: 'Activity' }));
  expect(list().getAllByRole('listitem').map((one) => one.textContent)).toEqual(['mercyLocked', 'girniLocked']);
  expect([asked(links.mercy), asked(links.girni)]).toEqual([0, 0]);
  await act(async () => { links.girni.set({ unlocked: true }); });
  await waitFor(() => expect(list().getAllByRole('button')).toHaveLength(1));
  expect(list().getAllByText('Locked')).toHaveLength(1);
  expect([asked(links.mercy), asked(links.girni)]).toEqual([0, 1]);
  await act(async () => { links.girni.set({ state: 'offline' }); });
  expect(list().getAllByText('Locked')).toHaveLength(1);
});
