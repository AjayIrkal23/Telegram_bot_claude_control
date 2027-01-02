import { act, fireEvent, renderHook, screen, waitFor } from '@testing-library/react';
import { useSyncExternalStore } from 'react';
import { afterEach, describe, expect, it } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import { LogsPage } from './LogsPage.tsx';
import type { Batch } from './types.ts';
import { useLines } from './useLines.ts';

type Row = { n: number };
const rows = (from: number, count: number) => Array.from({ length: count }, (_, i) => ({ n: from + i }));
const batch = (from: number, count: number, cursor: string): Batch<Row> => ({ rows: rows(from, count), skipped: 0, cursor });
const stream = (first: Batch<Row>) => renderHook(({ data }) => useLines<Row>(data, false, 'one'), { initialProps: { data: first } });
const ends = (lines: unknown[]) => [(lines[0] as Row).n, (lines.at(-1) as Row).n];

describe('the lines of a stream', () => {
  it('drops whole batches from the top and reads earlier lines from before the first one kept', () => {
    const view = stream(batch(0, 2000, 'a'));
    view.rerender({ data: batch(2000, 2000, 'b') });
    expect(ends(view.result.current.lines)).toEqual([2000, 3999]);
    expect(view.result.current.oldest).toBe('b');
  });

  it('keeps the earlier lines that he asked for while more come', () => {
    const view = stream(batch(200, 2900, 'b'));
    act(() => view.result.current.prepend(batch(0, 200, 'a')));
    view.rerender({ data: batch(3100, 200, 'c') });
    expect(ends(view.result.current.lines)).toEqual([0, 3299]);
    expect(view.result.current.oldest).toBe('a');
  });
});

describe('a stream that sends much at once', () => {
  const react = globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean };
  afterEach(() => { react.IS_REACT_ACT_ENVIRONMENT = true; });

  it('keeps every line of sixty batches that come in one go', async () => {
    let now = batch(0, 1, 'a');
    const listeners = new Set<() => void>();
    const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
    const view = renderHook(() => useLines<Row>(useSyncExternalStore(subscribe, () => now), false, 'one'));   // as the values of a topic reach a page
    react.IS_REACT_ACT_ENVIRONMENT = false;                                    // React as in a browser: each message is drawn by itself
    for (let i = 1; i < 60; i += 1) {
      now = batch(i, 1, `c${i}`);
      listeners.forEach((listener) => listener());
      await new Promise<void>((done) => { queueMicrotask(done); });
    }
    await new Promise((done) => { setTimeout(done, 50); });
    expect(view.result.current.lines.map((one) => (one as Row).n)).toEqual(Array.from({ length: 60 }, (_, i) => i));
  });
});

const line = (msg: string) => ({ t: 1_790_000_000, prio: 6, unit: 'ssh.service', msg });
const journal = { rows: [line('now')], skipped: 0, cursor: 's=5' };

describe('the journal page', () => {
  it('says why the earlier lines could not be read, and offers them again', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal } });
    const broken = { data: null, error: new VpcError('failed', 'The journal could not be read.'), stale: true, at: null };
    const real = view.link.topic.bind(view.link);
    view.link.topic = (name: string, args: any = {}) => (args.before ? { get: () => broken, subscribe: () => () => {} } : real(name, args));
    await act(async () => { fireEvent.click(await screen.findByRole('button', { name: 'Load earlier' })); });
    expect(await screen.findByText('The journal could not be read.')).toBeTruthy();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Load earlier' }).getAttribute('aria-busy')).toBeNull());
  });

  it('keeps the lines when a later reading fails, and says so above them', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal } });
    await screen.findByText(/now/);
    await act(async () => view.link.tell('journal', new VpcError('failed', 'journalctl ended.')));
    expect(screen.getByText(/now/)).toBeTruthy();
    expect(screen.getByRole('alert').textContent).toContain('journalctl ended.');
  });

  it('offers to clear the filters when nothing fits them', async () => {
    const view = renderArea(<LogsPage rest={['ssh.service']} />, { topics: { journal: { rows: [], skipped: 0, cursor: null } } });
    const asked: unknown[] = [];
    const real = view.link.topic.bind(view.link);
    view.link.topic = (name: string, args: any = {}) => { asked.push(args); return real(name, args); };
    const clear = await screen.findByRole('button', { name: 'Clear filters' });
    expect(screen.getByText('Only ssh.service')).toBeTruthy();
    fireEvent.click(clear);
    expect(asked).toContainEqual({ boot: 0, follow: true });
    expect(screen.queryByText('Only ssh.service')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Clear filters' })).toBeNull();
  });

  it('says that a search is running, which takes longer than a PC gets to answer', async () => {
    renderArea(<LogsPage rest={[]} />);
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'timeout' } });
    expect(await screen.findByText('mercy is searching its journal.', {}, { timeout: 2000 })).toBeTruthy();
  });

  it('searches the services for the filter on the PC', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal, services: { rows: [{ unit: 'cron.service' }], failed: 0 } } });
    const asked: unknown[] = [];
    const real = view.link.topic.bind(view.link);
    view.link.topic = (name: string, args: any = {}) => { if (name === 'services') asked.push(args); return real(name, args); };
    fireEvent.click(await screen.findByRole('button', { name: 'Filters' }));
    fireEvent.change(await screen.findByPlaceholderText('Find a service'), { target: { value: 'cron' } });
    await waitFor(() => expect(asked).toContainEqual({ scope: 'system', q: 'cron' }), { timeout: 2000 });
    expect(screen.getByRole('button', { name: 'cron.service' })).toBeTruthy();
  });
});
