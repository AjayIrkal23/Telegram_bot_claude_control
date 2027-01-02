import { act, cleanup, fireEvent, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { live } from '../../core/testing/fixtures.ts';
import { renderArea, type RenderAreaOptions } from '../../core/testing.tsx';
import { bars } from './testing/late.tsx';
import system from '../system/index.tsx';
import overview from './index.tsx';

vi.mock('uplot', () => ({ default: class { setData() {} setSize() {} destroy() {} } }));
afterEach(cleanup);

const GB = 1024 ** 3;
const slow = { disks: [{ mount: '/', fs: 'ext4', total: 100 * GB, used: 50 * GB, avail: 50 * GB }], temps: [], fans: [], smart: [], claude_sessions: 0 };
const topics = { live: live(false), slow, identity: { reboot_required: [] }, updates: { apt: [], snap: [], firmware: [] }, services: { rows: [], failed: 0 }, jobs: { rows: [] }, procs: { total: 0, rows: [] } };
const show = (over: Record<string, unknown> = {}, rest: string[] = [], extra: RenderAreaOptions = {}) =>
  renderArea(<overview.Page rest={rest} />, { topics: { ...topics, ...over }, areas: [overview, ...system], ...extra });

describe('a page of one figure while the PC does not answer', () => {
  it.each(['cpu', 'memory', 'gpu', 'disks'])('%s says that it does not answer, and since when', async (name) => {
    const view = show({}, [name]);
    await screen.findByRole('heading', { level: 1 });
    expect(screen.queryByText(/does not answer/)).toBeNull();
    const seen = new Date(2026, 11, 25, 14, 7).getTime();
    await act(async () => view.link.set({ state: 'offline', lastSeen: seen, offlineSince: seen + 86_000_000 }));
    expect(screen.getByRole('status').textContent).toMatch(/^mercy does not answer since .*(14:07|2:07)/);
  });

  it('says of a PC that is offline on purpose just that, without a try that cannot help', async () => {
    const view = show({}, ['cpu']);
    await screen.findByRole('heading', { level: 1 });
    const changes = [{ id: 'c', kind: 'timed', what: 'Wi-Fi off', net: true, state: 'pending', endsAt: Date.now() + 60_000 }] as never;
    await act(async () => view.link.set({ state: 'offline', lastSeen: Date.now(), changes }));
    expect(screen.getByRole('status').textContent).toBe('mercy is offline on purpose');
  });
});

it('leaves out what the PC does not say of a disk', async () => {
  const { fs: _, ...disk } = slow.disks[0];
  show({ slow: { ...slow, disks: [disk] } }, ['disks']);
  expect(await screen.findByText('50 of 100 GB used, 50 GB free')).toBeTruthy();
});

describe('a figure that could not be read at all', () => {
  it.each([['cpu', 'live'], ['memory', 'live'], ['gpu', 'live'], ['disks', 'slow']])('%s offers to ask again', async (name, topic) => {
    const view = show({ [topic]: new VpcError('failed', 'Something went wrong on mercy.') }, [name]);
    const asked = vi.spyOn(view.link, 'topic');
    fireEvent.click(await screen.findByRole('button', { name: 'Try again' }));
    expect(asked).toHaveBeenCalledWith(topic, { turn: 1 });
  });
});

describe('the overview', () => {
  it('says why the disk is old at the disk, not above the processor', async () => {
    const view = show();
    await screen.findByRole('button', { name: /^Disk/ });
    await act(async () => view.link.tell('slow', new VpcError('failed', 'The sensors could not be read.')));
    const alert = screen.getByRole('alert');
    const before = (node: Element) => Boolean(alert.compareDocumentPosition(node) & Node.DOCUMENT_POSITION_PRECEDING);
    expect(before(screen.getByRole('button', { name: /^Memory/ }))).toBe(true);
  });

  it('draws no lone dash where the programs are still to come', async () => {
    show({ procs: undefined });
    await screen.findByText('Busiest programs');
    expect(screen.getByText('Busiest programs').closest('section')!.textContent).toBe('Busiest programs');
  });

  it('says in the power row that a PC has no power modes', async () => {
    show({}, [], { act: () => [] });
    expect((await screen.findByRole('button', { name: /^Power/ })).textContent).toBe('PowerNo modes');
  });

  it('says so when the PC names no disk, and when no program runs', async () => {
    show({ slow: { ...slow, disks: [] } });
    expect((await screen.findByRole('button', { name: /^Disk/ })).textContent).toContain('not reported');
    expect(screen.getByText('No program is running.')).toBeTruthy();
  });
});

describe('a page of one figure that was never read', () => {
  it.each(['cpu', 'memory', 'gpu', 'disks'])('%s of a PC that does not answer draws no bars, says so once and tries again', async (name) => {
    const view = renderArea(<overview.Page rest={[name]} />, { areas: [overview, ...system] });
    await act(async () => view.link.set({ state: 'offline' }));
    expect(screen.getAllByText(/does not answer/)).toHaveLength(1);
    expect(await bars()).toEqual([]);
    const retry = vi.spyOn(view.link, 'retry').mockResolvedValue();
    fireEvent.click(screen.getByRole('button', { name: 'Try now' }));
    expect(retry).toHaveBeenCalledOnce();
  });

  it.each([['cpu', 'live'], ['memory', 'live'], ['gpu', 'live'], ['disks', 'slow']])('%s keeps its old figures on view when it is asked once more', async (name, topic) => {
    const view = show({}, [name]);
    await act(async () => view.link.tell(topic, new VpcError('failed', 'Something went wrong on mercy.')));
    const before = view.container.textContent;
    // The second question has no answer yet: what went wrong stays, and its button works until the answer is there.
    const real = view.link.topic.bind(view.link);
    const nothing = { data: null, error: null, stale: true, at: null };
    view.link.topic = (name_: string, args: { turn?: number } = {}) => (args.turn ? { get: () => nothing, subscribe: () => () => {} } : real(name_, args));
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Try again' })); });
    expect(view.container.textContent).toBe(before);
    expect(screen.getByRole('button', { name: 'Try again' }).getAttribute('aria-busy')).toBe('true');
    expect(document.querySelector('[data-stale="true"]')).not.toBeNull();
  });
});
