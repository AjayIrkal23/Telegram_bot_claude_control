import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { holdToConfirm, renderArea, typePin, type RenderAreaOptions } from '../testing.tsx';
import type { LiveChange } from '../types/wire.ts';
import { useAct } from './useAct.ts';

/** A page with one button that runs an action and keeps what came of it. */
function setUp(id: string, args: object = {}, options: RenderAreaOptions & { opts?: object } = {}) {
  const seen: { data?: any; error?: any } = {};
  function Page() {
    const run = useAct();
    return <button type="button" onClick={() => { run(id, args, options.opts).then((data) => { seen.data = data; }, (error) => { seen.error = error; }); }}>go</button>;
  }
  const view = renderArea(<Page />, options);
  const press = () => act(async () => { fireEvent.click(screen.getByRole('button', { name: 'go' })); });
  return { ...view, seen, press };
}
const click = (name: string | RegExp) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });

test('Wi-Fi asks for off and not for on, and the words name the right one', async () => {
  const on = setUp('net.wifi.radio', { on: true });
  await on.press();
  expect(on.link.ran).toMatchObject([{ id: 'net.wifi.radio', args: { on: true }, signed: true }]);
  expect(await screen.findByText('Wi-Fi is on.')).toBeTruthy();
  on.unmount();
  const off = setUp('net.wifi.radio', { on: false });
  await off.press();
  expect(screen.getByText(/Turn off Wi-\u2060?Fi on mercy\?/)).toBeTruthy();
  expect(off.link.ran).toEqual([]);
  await click('Cancel');
  expect(off.seen.error).toMatchObject({ code: 'cancelled' });
  expect(off.link.ran).toEqual([]);
});

test.each([[true, 'on'], [false, 'off']])('on a shared PC Wi-Fi asks for both: %s', async (value, word) => {
  const { press, link } = setUp('net.wifi.radio', { on: value }, { pc: 'girni', caps: { wifi: true } });
  await press();
  expect(screen.getByText(new RegExp(`Turn ${word} Wi-\u2060?Fi on girni\\?`))).toBeTruthy();
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(link.ran).toMatchObject([{ id: 'net.wifi.radio', args: { on: value } }]));
});

test('what root does without a question is signed and asks for no PIN', async () => {
  const { press, link, seen } = setUp('sys.hostname', { pretty: 'x' }, { act: () => ({ saved: 1 }) });
  await press();
  await waitFor(() => expect(seen.data).toEqual({ saved: 1 }));
  expect(link.ran).toMatchObject([{ id: 'sys.hostname', signed: true }]);
});

test('a danger is held, then proved with the PIN, and a button that is let go too early does nothing', async () => {
  const { press, link } = setUp('user.delete', { name: 'guest', remove_files: false });
  await press();
  const hold = screen.getByRole('button', { name: 'Hold to delete the user guest from mercy' });
  expect(document.activeElement?.textContent).toBe('Cancel');
  fireEvent.pointerDown(hold);
  fireEvent.pointerUp(hold);
  await act(() => new Promise((done) => { setTimeout(done, 1300); }));
  expect(screen.queryByText(/for this one step/)).toBeNull();
  await holdToConfirm();
  expect(await screen.findByText('The PIN of mercy, for this one step')).toBeTruthy();
  expect(link.ran).toEqual([]);
  await typePin();
  await waitFor(() => expect(link.ran).toMatchObject([{ id: 'user.delete', signed: true }]));
});

test('with a keyboard the name of the PC is typed in place of holding', async () => {
  const { press, link } = setUp('user.delete', { name: 'guest', remove_files: false }, { switches: { danger_minutes: 240 } });
  await press();
  const field = screen.getByRole('textbox');
  fireEvent.change(field, { target: { value: 'girni' } });
  fireEvent.submit(field);
  expect(link.ran).toEqual([]);
  fireEvent.change(field, { target: { value: 'Mercy' } });
  await act(async () => { fireEvent.submit(field); });
  await waitFor(() => expect(link.ran).toMatchObject([{ id: 'user.delete' }]));
});

test('while the last proof still holds, the PIN sheet comes only when the PC asks for it', async () => {
  let need = false;
  const { press, link } = setUp('user.delete', { name: 'guest', remove_files: false }, {
    switches: { danger_minutes: 240 }, act: () => { if (need) { need = false; throw new VpcError('need_pin', ''); } return true; },
  });
  await press();
  await holdToConfirm();
  await waitFor(() => expect(link.ran).toHaveLength(1));
  expect(screen.queryByText(/for this one step/)).toBeNull();
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  need = true;
  await press();
  await holdToConfirm();
  expect(await screen.findByText(/for this one step/)).toBeTruthy();
  await typePin();
  await waitFor(() => expect(link.ran).toHaveLength(3));
});

test('what lets somebody in needs a proof of its own every time', async () => {
  const { press, link } = setUp('vpc.pair.code', {}, { switches: { danger_minutes: 240 } });
  await press();
  await holdToConfirm();
  expect(await screen.findByText(/for this one step/)).toBeTruthy();
  expect(link.ran).toEqual([]);
});

test('a wrong PIN stays on the keypad with the tries that are left', async () => {
  let tries = 4;
  const { press, link, seen } = setUp('user.delete', { name: 'guest', remove_files: false }, {
    act: () => { if (tries === 4) { tries -= 1; throw new VpcError('wrong_pin', '', { tries_left: 3 }); } return true; },
  });
  await press();
  await holdToConfirm();
  await typePin();
  expect((await screen.findByRole('alert')).textContent).toBe('Wrong PIN. 3 tries left.');
  await typePin();
  await waitFor(() => expect(seen.data).toBe(true));
  expect(link.ran).toHaveLength(2);
});

test('a protected thing offers the action that does it, with its reason', async () => {
  const { press, link } = setUp('svc.system', { unit: 'gdm.service', op: 'restart' }, {
    act: (id) => {
      if (id === 'svc.system') throw new VpcError('need_danger', '', { why: 'The desktop ends and every open program closes.', act: 'svc.protected', args: { unit: 'gdm.service', op: 'restart' } });
      return true;
    },
  });
  await press();
  await click('Restart gdm.service on mercy');
  expect(await screen.findByText('Restart gdm.service on mercy?')).toBeTruthy();
  expect(screen.getByText('The desktop ends and every open program closes.')).toBeTruthy();
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(link.ran.map(({ id }) => id)).toEqual(['svc.system', 'svc.protected']));
});

test('a refusal says why, and never a bare code', async () => {
  const { press, seen } = setUp('power.profile', { name: 'balanced' }, { act: () => { throw new VpcError('refused', 'Without it nobody can reach mercy from here.'); } });
  await press();
  expect(await screen.findByText('mercy refused')).toBeTruthy();
  expect(screen.getByText('Without it nobody can reach mercy from here.')).toBeTruthy();
  expect(seen.error).toMatchObject({ code: 'refused' });
});

test('a job answers with its id and says nothing about being done', async () => {
  const { press, seen } = setUp('pkg.apt.refresh', {}, { act: () => ({ job: 'j1' }) });
  await press();
  await waitFor(() => expect(seen.data).toEqual({ job: 'j1' }));
  expect(screen.queryByText('Done.')).toBeNull();
});

test('what only looks shows no "Done.", what changes something does', async () => {
  const query = setUp('net.public_ip', {}, { act: () => ({ ip: '1.2.3.4' }) });
  await query.press();
  await waitFor(() => expect(query.seen.data).toBeTruthy());
  expect(screen.queryByText('Done.')).toBeNull();
  query.unmount();
  const change = setUp('power.profile', { name: 'balanced' });
  await change.press();
  expect(await screen.findByText('Done.')).toBeTruthy();
});

test('a locked PC asks for the unlock first, a quiet query only says so', async () => {
  const { press, link, seen } = setUp('power.profile', { name: 'balanced' }, { unlocked: false });
  await press();
  expect(await screen.findByText('The PIN of mercy')).toBeTruthy();
  expect(link.ran).toEqual([]);
  await typePin();
  await waitFor(() => expect(link.ran).toHaveLength(1));
  expect(seen.data).toBe(true);
  link.set({ unlocked: false });
  const quiet = setUp('settings.list', { panel: 'mouse' }, { unlocked: false, opts: { quiet: true } });
  await act(async () => { fireEvent.click(screen.getAllByRole('button', { name: 'go' })[1]); });
  await waitFor(() => expect(quiet.seen.error).toMatchObject({ code: 'locked' }));
});

test('what the PC lacks is refused with a sentence before anything is sent', async () => {
  const { press, link } = setUp('bt.power', { on: true }, { pc: 'girni' });
  await press();
  expect(await screen.findByText('girni has no Bluetooth adapter.')).toBeTruthy();
  expect(link.ran).toEqual([]);
});

test('Restart lists who is there and what stops, also when that is nothing or the PC does not say it', async () => {
  let running: object[] | null = [{ name: 'cvat', why: 'CVAT stops' }];
  const { press } = setUp('power.reboot', { delay_min: 0 }, {
    pc: 'girni', act: (id) => {
      if (id !== 'power.impact') return true;
      if (!running) throw new VpcError('failed', '');
      return { running, users: [{ user: 'docketrun', idle_s: 180 }] };
    },
  });
  await press();
  expect(await screen.findByText('Restart girni?')).toBeTruthy();
  expect(screen.getByText(/^Colleagues work on girni\. These programs stop: cvat\. What runs/)).toBeTruthy();
  expect([...document.querySelectorAll('dialog li')].map((row) => row.textContent)).toEqual(['docketrunlogged in, idle for 3 min', 'cvatCVAT stops']);
  expect(screen.getByRole('button', { name: 'Hold to restart girni' })).toBeTruthy();
  for (const [next, says] of [[[], 'No program that others depend on stops.'], [null, 'girni did not say which programs stop.']] as const) {
    await click('Cancel');
    running = next && [...next];
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    await press();
    expect(await screen.findByText(new RegExp(`^Colleagues work on girni\\. ${says} What runs`))).toBeTruthy();
  }
});

test('what keeps no line in the log still says its own words, and nothing where it has none', async () => {
  const copied = setUp('clip.set', { text: 'x' });
  await copied.press();
  expect(await screen.findByText('Copied to mercy.')).toBeTruthy();
  copied.unmount();
  await setUp('sound.mute', { on: true, kind: 'sink', id: 1 }).press();
  expect(screen.queryByText('Done.')).toBeNull();
});

const change = (over: Partial<LiveChange>): LiveChange => ({
  id: 'c1', kind: 'rev', what: 'DNS of Home', net: false, seconds_left: 31, state: 'pending', keep_act: 'change.keep', endsAt: Date.now() + 31_000, ...over,
});

test('while a change waits, the next one that could cut the link waits too', async () => {
  const { press, link, seen } = setUp('net.dns.set', { uuid: 'u', auto: true });
  act(() => link.set({ changes: [change({})] }));
  await press();
  expect(await screen.findByText('Keep or undo the change that is waiting first.')).toBeTruthy();
  expect(seen.error).toMatchObject({ code: 'busy' });
});

test('a PC that has locked itself meanwhile still asks, and Keep unlocks it first', async () => {
  const { link } = setUp('power.lock', {}, { unlocked: false });
  act(() => link.set({ state: 'locked', changes: [change({})] }));
  expect(screen.getByText('DNS of Home on mercy')).toBeTruthy();
  await click('Keep on mercy');
  expect(await screen.findByText('The PIN of mercy')).toBeTruthy();
  await typePin();
  await waitFor(() => expect(link.ran.map(({ id }) => id)).toEqual(['change.keep']));
});

test('Keep over a network change opens a new socket when the PC refuses the old one, and is said again', async () => {
  let first = true;
  const { link } = setUp('power.lock', {}, { act: (id) => { if (id === 'change.keep_root' && first) { first = false; throw new VpcError('refused', 'Only a new connection may keep this.'); } return true; } });
  const reopen = vi.spyOn(link, 'reopen').mockImplementation(() => { link.set({ state: 'connecting' }); setTimeout(() => link.set({ state: 'ready' }), 5); });
  act(() => link.set({ changes: [change({ net: true, keep_act: 'change.keep_root' })] }));
  expect(screen.getByText(/^3[01] s$/)).toBeTruthy();
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Keep on mercy' })); await new Promise((done) => { setTimeout(done, 30); }); });
  expect(reopen).toHaveBeenCalledTimes(1);
  expect(link.ran.map(({ id }) => id)).toEqual(['change.keep_root', 'change.keep_root']);
});
