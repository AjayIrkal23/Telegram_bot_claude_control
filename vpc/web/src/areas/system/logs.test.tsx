import { act, fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { askedText, holdToConfirm, renderArea, sayYes, typePin } from '../../core/testing.tsx';
import { ContainerLogs } from './ContainerLogs.tsx';
import { ContainersPage } from './ContainersPage.tsx';
import { LogsPage } from './LogsPage.tsx';
import { currentPath } from '../../core/state/nav.ts';
import type { ContainerRow } from './types.ts';

const line = (msg: string, over = {}) => ({ t: 1_790_000_000, prio: 6, unit: 'ssh.service', msg, ...over });
const batch = (rows: unknown[], over = {}) => ({ rows, skipped: 0, cursor: 's=1', ...over });
const asked = (view: ReturnType<typeof renderArea>) => {
  const all: [string, any][] = [];
  const topic = view.link.topic.bind(view.link);
  view.link.topic = (name: string, args: any = {}) => { all.push([name, args]); return topic(name, args); };
  return all;
};

describe('the journal', () => {
  it('follows this boot, adds each batch and says how many were skipped', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal: batch([line('first')]) } });
    expect(await screen.findByText(/first/)).toBeTruthy();
    await act(async () => view.link.tell('journal', batch([line('second', { prio: 3 })], { skipped: 300, cursor: 's=9' })));
    expect(screen.getByText(/second/)).toBeTruthy();
    expect(screen.getByText(/first/)).toBeTruthy();
    expect(screen.getByText('300 lines skipped')).toBeTruthy();
  });

  it('loads the lines before the oldest one and puts them on top', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal: batch([line('now')], { cursor: 's=5' }) } });
    const older = { data: batch([line('long ago')], { cursor: null }), error: null, stale: false, at: 1 };
    const real = view.link.topic.bind(view.link);
    const asked: any[] = [];
    view.link.topic = (name: string, args: any = {}) => {
      if (!args.before) return real(name, args);
      asked.push(args);
      return { get: () => older, subscribe: () => () => {} };
    };
    await screen.findByText(/now/);
    expect(screen.getAllByRole('listitem')[0].textContent).toBe('Load earlier');          // above the oldest line
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Load earlier' })); });
    expect(asked[0]).toEqual({ boot: 0, follow: false, before: 's=5' });
    expect(screen.getAllByRole('listitem')[0].textContent).toContain('long ago');
    expect(screen.getAllByRole('listitem')[1].textContent).toContain('now');
    expect(screen.queryByRole('button', { name: 'Load earlier' })).toBeNull();        // nothing lies before it
  });

  it('asks the PC for the priority, the text and the boot; the one before cannot be followed', async () => {
    const view = renderArea(<LogsPage rest={['ssh.service']} />, { topics: { journal: batch([]) } });
    const all = asked(view);
    expect(await screen.findByText('Only ssh.service')).toBeTruthy();
    fireEvent.click(screen.getByRole('tab', { name: 'Errors' }));
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'fail' } });
    await vi.waitFor(() => expect(all).toContainEqual(['journal', { unit: 'ssh.service', priority: 'err', q: 'fail', boot: 0, follow: true }]), { timeout: 2000 });
    fireEvent.click(screen.getByRole('button', { name: 'Filters (1)' }));
    fireEvent.click(await screen.findByRole('tab', { name: 'The one before' }));
    expect(all.at(-1)).toEqual(expect.arrayContaining(['journal']));
    expect(all).toContainEqual(['journal', { unit: 'ssh.service', priority: 'err', q: 'fail', boot: -1, follow: false }]);
    const follow = screen.getByRole('button', { name: 'Follow' }) as HTMLButtonElement;
    expect([follow.disabled, follow.getAttribute('aria-pressed')]).toEqual([true, 'false']);
  });

  it('a user service is asked of the user journal', async () => {
    const view = renderArea(<LogsPage rest={['user', 'pipewire.service']} />, { topics: { journal: batch([]) } });
    const all = asked(view);
    expect(await screen.findByText('Only pipewire.service')).toBeTruthy();
    fireEvent.click(screen.getByRole('tab', { name: 'Errors' }));
    expect(all).toContainEqual(['journal', { user_unit: 'pipewire.service', priority: 'err', boot: 0, follow: true }]);
  });

  it('a line is shown whole with a tap', async () => {
    renderArea(<LogsPage rest={[]} />, { topics: { journal: batch([line('a very long line')]) } });
    fireEvent.click(await screen.findByRole('button', { name: /a very long line/ }));
    expect((await screen.findByRole('dialog')).textContent).toContain('a very long line');
  });
});

const box = (over: Partial<ContainerRow>): ContainerRow => ({
  id: 'ab'.repeat(32), name: 'web', image: 'nginx', state: 'running', status: 'Up 2 days', project: 'site', cpu: 2, mem: 10 * 1024 ** 2, ports: ['0.0.0.0:80->80/tcp'], ...over,
});
const press = (name: string) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });

describe('the containers', () => {
  it('stand by compose project with figures and ports', async () => {
    renderArea(<ContainersPage rest={[]} />, { topics: { containers: { rows: [box({}), box({ id: 'cd'.repeat(32), name: 'loose', project: '', state: 'exited' })] } } });
    expect(await screen.findByRole('heading', { name: 'site' })).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'On their own' })).toBeTruthy();
    expect(screen.getByText('2 %, 10 MB')).toBeTruthy();
    expect(screen.getAllByRole('button', { name: /^webnginx, 0\.0\.0\.0:80->80\/tcp|^loosenginx, 0\.0\.0\.0:80->80\/tcp/ })).toHaveLength(2);
    expect(screen.getAllByText('0.0.0.0:80->80/tcp')).toHaveLength(2);                      // in one piece
  });

  it('stops with container.op after asking, and offers the logs', async () => {
    const view = renderArea(<ContainersPage rest={[]} />, { topics: { containers: { rows: [box({})] } } });
    fireEvent.click(await screen.findByRole('button', { name: /^web/ }));
    await press('Stop');
    expect(await screen.findByText('Stop web on mercy?')).toBeTruthy();
    await sayYes();
    await vi.waitFor(() => expect(view.link.ran[0]).toMatchObject({ id: 'container.op', args: { op: 'stop' }, signed: true }));
  });

  it('a protected one says what stops only in the question, and runs container.protected', async () => {
    const why = 'CVAT stops; its containers are removed.';
    const view = renderArea(<ContainersPage rest={[]} />, { pc: 'girni', topics: { containers: { rows: [box({ name: 'cvat_server', project: 'cvat', protect: ['danger', why] })] } } });
    fireEvent.click(await screen.findByRole('button', { name: /cvat_server/ }));
    expect(await screen.findByRole('dialog', { name: 'cvat_server' })).toBeTruthy();
    expect(screen.queryByText(why)).toBeNull();
    await press('Stop');
    expect(await askedText()).toBe(`Stop cvat_server on girni? Colleagues work on girni. ${why}`);
    expect(view.link.ran).toHaveLength(0);
    await holdToConfirm();
    await typePin();
    await vi.waitFor(() => expect(view.link.ran.at(-1)).toMatchObject({ id: 'container.protected', args: { op: 'stop' }, signed: true }));
  });

  it('opens the output of one and marks the error stream', async () => {
    renderArea(<ContainersPage rest={[]} />, { topics: { containers: { rows: [box({})] } } });
    fireEvent.click(await screen.findByRole('button', { name: /^web/ }));
    await press('Logs');
    expect(currentPath()).toEqual(['mercy', 'settings', 'containers', 'ab'.repeat(32)]);
  });

  it('follows the output of one; Follow off holds what is on view and reads nothing again', async () => {
    const view = renderArea(<ContainerLogs id={'ab'.repeat(32)} />, {
      topics: { containers: { rows: [box({})] }, container_logs: batch([{ t: null, stream: 'err', line: 'boom' }]) },
    });
    const all = asked(view);
    expect(await screen.findByRole('heading', { name: 'web' })).toBeTruthy();
    expect((await screen.findByText(/boom/)).closest('button')?.dataset.bad).toBe('true');
    const follow = screen.getByRole('button', { name: 'Follow' });
    fireEvent.click(follow);
    await act(async () => view.link.tell('container_logs', batch([{ t: null, stream: 'out', line: 'later' }])));
    expect(follow.getAttribute('aria-pressed')).toBe('false');
    expect(screen.getByText(/boom/)).toBeTruthy();
    expect(screen.queryByText(/later/)).toBeNull();
    expect(all.filter(([, args]) => args.follow === false)).toEqual([]);
    fireEvent.click(follow);
    expect(await screen.findByText(/later/)).toBeTruthy();
  });
});
