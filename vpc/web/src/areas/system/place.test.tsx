import { act, fireEvent, renderHook, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import { LogsPage } from './LogsPage.tsx';
import type { Batch } from './types.ts';
import { useLines } from './useLines.ts';

const ROW = 48;
const line = (n: number) => ({ t: 1_790_000_000 + n, prio: 6, unit: 'ssh.service', msg: `line ${n}.` });
const batch = (from: number, count: number, cursor: string | null) => ({ rows: Array.from({ length: count }, (_, i) => line(from + i)), skipped: 0, cursor });

/** jsdom lays nothing out: the list as a browser has it, with ten rows on view. */
function measured(): HTMLElement {
  const list = screen.getByRole('list');
  Object.defineProperty(list, 'clientHeight', { value: 10 * ROW });
  Object.defineProperty(list, 'scrollHeight', { get: () => parseFloat((list.firstElementChild as HTMLElement).style.height) });
  return list;
}
const scrollTo = (list: HTMLElement, top: number) => { list.scrollTop = top; fireEvent.scroll(list); };
/** What stands `down` rows below the upper edge of the list. */
function at(list: HTMLElement, down = 0): string {
  fireEvent.scroll(list);
  return list.querySelector(`[aria-posinset="${Math.round(list.scrollTop / ROW) + down + 1}"]`)!.textContent!;
}

describe('the numbers of the lines', () => {
  type Row = ReturnType<typeof line>;
  const stream = (data: Batch<Row>) => renderHook((props) => useLines<Row>(props.data, props.stale, props.key), { initialProps: { data, stale: false, key: 'one' } });

  it('go on when lines leave at the top, and below zero for earlier ones', () => {
    const view = stream(batch(0, 2000, 'a'));
    const { round } = view.result.current;
    expect(view.result.current.first).toBe(0);
    view.rerender({ data: batch(2000, 2000, 'b'), stale: false, key: 'one' });
    expect(view.result.current.first).toBe(2000);
    act(() => view.result.current.prepend(batch(1700, 300, 'c')));
    expect(view.result.current.first).toBe(1700);
    expect(view.result.current.round).toBe(round);
  });

  it.each([
    ['another question', { stale: false, key: 'two' }],
    ['a stream that was interrupted', { stale: true, key: 'one' }],
  ])('start anew with %s', (_, change) => {
    const view = stream(batch(0, 5, 'a'));
    act(() => view.result.current.prepend(batch(-5, 5, null)));
    const { round } = view.result.current;
    view.rerender({ data: batch(0, 5, 'a'), ...change });
    view.rerender({ data: batch(3, 5, 'b'), stale: false, key: change.key });
    expect(view.result.current.first).toBe(0);
    expect(view.result.current.round).toBeGreaterThan(round);
  });
});

describe('the place where he reads', () => {
  it('stays when the oldest lines go', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal: batch(0, 1500, 'a') } });
    await screen.findByRole('list');
    await act(async () => view.link.tell('journal', batch(1500, 1500, 'b')));
    const list = measured();
    scrollTo(list, 2001 * ROW);
    expect(at(list)).toContain('line 2000.');
    await act(async () => view.link.tell('journal', batch(3000, 600, 'c')));       // too many: the first 1,500 go
    expect(at(list)).toContain('line 2000.');
  });

  it('stays when earlier lines come above it', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal: batch(200, 300, 'b') } });
    const older = { data: batch(0, 200, null), error: null, stale: false, at: 1 };
    const real = view.link.topic.bind(view.link);
    view.link.topic = (name: string, args: any = {}) => (args.before ? { get: () => older, subscribe: () => () => {} } : real(name, args));
    await screen.findByRole('list');
    const list = measured();
    scrollTo(list, 0);
    expect([at(list), at(list, 1)]).toEqual(['Load earlier', expect.stringContaining('line 200.')]);
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Load earlier' })); });
    expect([at(list), at(list, 1)]).toEqual([expect.stringContaining('line 199.'), expect.stringContaining('line 200.')]);
  });

  it('is the end while he follows there, also when the oldest lines go', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal: batch(0, 2900, 'a') } });
    await screen.findByRole('list');
    const list = measured();
    scrollTo(list, list.scrollHeight - list.clientHeight);
    await act(async () => view.link.tell('journal', batch(2900, 200, 'b')));
    expect(list.scrollTop).toBeGreaterThanOrEqual(list.scrollHeight - list.clientHeight);
  });
});

describe('the lines of a new place', () => {
  // jsdom sends no event when a list is moved; a browser sends it a frame later, and the list would stand empty until then.
  it('are drawn at once while he follows', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal: batch(0, 200, 'a') } });
    await screen.findByRole('list');
    const list = measured();
    scrollTo(list, list.scrollHeight - list.clientHeight);
    await act(async () => view.link.tell('journal', batch(200, 200, 'b')));
    expect(screen.getByText(/line 399\./)).toBeTruthy();
  });

  it('are drawn at once when the oldest go', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal: batch(0, 1500, 'a') } });
    await screen.findByRole('list');
    await act(async () => view.link.tell('journal', batch(1500, 1500, 'b')));
    scrollTo(measured(), 2001 * ROW);
    await act(async () => view.link.tell('journal', batch(3000, 600, 'c')));
    expect(screen.getByText(/line 2000\./)).toBeTruthy();
  });
});

describe('a line', () => {
  it('has its time to the second, on its row and over the whole text', async () => {
    renderArea(<LogsPage rest={[]} />, { topics: { journal: { rows: [{ ...line(0), t: new Date(2026, 8, 21, 19, 43, 7).getTime() / 1000 }], skipped: 0, cursor: null } } });
    const row = await screen.findByRole('button', { name: /line 0\./ });
    expect(row.textContent).toContain('19:43:07 ssh.service');
    fireEvent.click(row);
    // The spaces of the date hold, so that a title of two rows does not break inside it.
    expect(screen.getByRole('heading', { name: /^Line of .*19:43:07$/ }).textContent).toMatch(/^Line of \d+\u00a0\S+(\u00a0\d{4})?, /);
  });

  it('is greyed while its stream is broken', async () => {
    const view = renderArea(<LogsPage rest={[]} />, { topics: { journal: batch(0, 3, 'a') } });
    await screen.findByText(/line 1\./);
    expect(screen.getByText(/line 1\./).closest('[data-stale]')).toBeNull();
    await act(async () => view.link.tell('journal', new VpcError('failed', 'journalctl ended.')));
    expect(screen.getByText(/line 1\./).closest('[data-stale]')).not.toBeNull();
  });

  it('that was left out is one line, not lines', async () => {
    renderArea(<LogsPage rest={[]} />, { topics: { journal: { ...batch(0, 3, 'a'), skipped: 1 } } });
    expect(await screen.findByText('1 line skipped')).toBeTruthy();
  });
});
