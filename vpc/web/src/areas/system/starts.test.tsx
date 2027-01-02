import { act, fireEvent, renderHook, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { askedText, renderArea } from '../../core/testing.tsx';
import { ContainerLogs } from './ContainerLogs.tsx';
import { ContainersPage } from './ContainersPage.tsx';
import type { ContainerRow } from './types.ts';
import { upFor, useStarts } from './useStarts.ts';

const ID = 'ab'.repeat(32);
const OTHER = 'cd'.repeat(32);
const box = (over: Partial<ContainerRow> = {}): ContainerRow => ({
  id: ID, name: 'web', image: 'nginx', state: 'running', status: 'Up 2 days', project: '', cpu: 2, mem: 1024, ports: [], ...over,
});
const out = (line: string) => ({ rows: [{ t: null, stream: 'out', line }], skipped: 0 });

describe('how long a container is up, in the words of Docker', () => {
  it('grows from each of its words to the next', () => {
    const words = ['Less than a second', '1 second', '59 seconds', 'About a minute', '59 minutes', 'About an hour', '47 hours', '2 days', '13 days', '2 weeks', '8 weeks', '2 months', '24 months', '2 years'];
    const seconds = words.map((word) => upFor(`Up ${word} (healthy)`)!);
    expect(seconds).toEqual([...seconds].sort((a, b) => a - b));
    expect(new Set(seconds).size).toBe(words.length);
  });

  it.each(['Exited (0) 3 days ago', 'Created', 'Restarting (1) 5 seconds ago', 'Dead'])('is nothing for "%s"', (status) => {
    expect(upFor(status)).toBeNull();
  });
});

describe('the starts that are seen', () => {
  const seen = (...states: (string | undefined)[]) => {
    const view = renderHook(({ status }) => useStarts(status), { initialProps: { status: states[0] } });
    states.slice(1).forEach((status) => view.rerender({ status }));
    return view.result.current;
  };
  it.each([
    ['the first look', [undefined, 'Up 2 days'], 0],
    ['time that goes by', ['Up 59 minutes', 'Up About an hour', 'Up 2 hours'], 0],
    ['one that comes up', ['Exited (0) 3 days ago', 'Up 1 second'], 1],
    ['a restart between two looks', ['Up 2 days', 'Up Less than a second'], 1],
    ['a list that is gone for a moment', ['Up 2 days', undefined, 'Up 2 days'], 0],
    ['two restarts', ['Up 2 days', 'Restarting (1) 1 second ago', 'Up 1 second', 'Exited (1) 1 second ago', 'Up 1 second'], 2],
  ])('%s', (_, states, starts) => expect(seen(...states)).toBe(starts));
});

describe('the output of a container', () => {
  it('is asked for again after a restart, and what stands there stays until the answer', async () => {
    const view = renderArea(<ContainerLogs id={ID} />, { topics: { containers: { rows: [box()] }, container_logs: out('before') } });
    await screen.findByText(/before/);
    const asked: any[] = [];
    const real = view.link.topic.bind(view.link);
    const silent = { data: null, error: null, stale: true, at: null };
    view.link.topic = (name: string, args: any = {}) => {
      if (name !== 'container_logs') return real(name, args);
      asked.push(args);
      return args.start ? { get: () => silent, subscribe: () => () => {} } : real(name, args);
    };
    await act(async () => view.link.tell('containers', { rows: [box({ status: 'Up 1 second' })] }));
    expect(asked.at(-1)).toEqual({ id: ID, follow: true, start: 1 });
    expect(screen.getByText(/before/)).toBeTruthy();
  });

  it('is greyed when the PC cannot read it any more', async () => {
    const view = renderArea(<ContainerLogs id={ID} />, { topics: { containers: { rows: [box()] }, container_logs: out('before') } });
    await screen.findByText(/before/);
    await act(async () => view.link.tell('container_logs', new VpcError('failed', 'Docker does not answer.')));
    expect(screen.getByRole('alert').textContent).toBe('Docker does not answer.Try again');
    expect(screen.getByText(/before/).closest('[data-stale]')).not.toBeNull();
  });

  it('holds nothing still for another container', async () => {
    function Two() {
      const [id, setId] = useState(ID);
      return <><button type="button" onClick={() => setId(OTHER)}>the next one</button><ContainersPage rest={[id]} /></>;
    }
    renderArea(<Two />, { topics: { containers: { rows: [box(), box({ id: OTHER, name: 'db' })] }, container_logs: out('hello') } });
    const follow = () => screen.getByRole('button', { name: 'Follow' }).getAttribute('aria-pressed');
    fireEvent.click(await screen.findByRole('button', { name: 'Follow' }));
    expect(follow()).toBe('false');
    fireEvent.click(screen.getByRole('button', { name: 'the next one' }));
    expect(await screen.findByRole('heading', { name: 'db' })).toBeTruthy();
    expect(follow()).toBe('true');
  });
});

describe('a protected container that does not run', () => {
  const why = 'CVAT stops; its containers are removed.';
  const down = box({ name: 'cvat_server', state: 'exited', status: 'Exited (0) 3 days ago', protect: ['danger', why] });
  const open = async () => fireEvent.click(await screen.findByRole('button', { name: /cvat_server/ }));
  const press = (name: string) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });

  it('starts like any other, at once: nothing stops, so nothing is held', async () => {
    const view = renderArea(<ContainersPage rest={[]} />, { pc: 'girni', topics: { containers: { rows: [down] } } });
    await open();
    await press('Start');
    await waitFor(() => expect(view.link.ran.at(-1)).toMatchObject({ id: 'container.op', args: { op: 'start' } }));
    expect(screen.queryByRole('button', { name: /^Hold/ })).toBeNull();
  });

  it('is still held for a restart', async () => {
    renderArea(<ContainersPage rest={[]} />, { pc: 'girni', topics: { containers: { rows: [down] } } });
    await open();
    await press('Restart');
    expect(await askedText()).toBe('Restart cvat_server on girni? Colleagues work on girni.');          // nothing stops: it does not run
  });
});
