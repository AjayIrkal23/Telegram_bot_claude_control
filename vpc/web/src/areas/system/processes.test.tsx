import { act, fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { askedText, holdToConfirm, renderArea, sayYes, typePin } from '../../core/testing.tsx';
import { currentPath } from '../../core/state/nav.ts';
import { toasts } from '../../core/state/overlays.ts';
import { ProcessesPage } from './ProcessesPage.tsx';
import { asTree } from './procTree.ts';
import type { ProcRow } from './types.ts';

const row = (over: Partial<ProcRow>): ProcRow => ({
  pid: 100, ppid: 1, start: 5000, name: 'firefox', user: 'mercy', cpu: 8, rss: 1024 ** 3, nice: 0, unit: '', own: true,
  cmd: '/usr/bin/firefox --password ***', ...over,
});
const procs = (...rows: ProcRow[]) => ({ total: 500, rows });
const show = (rows: ProcRow[], pc = 'mercy', acts?: (id: string, args: any) => unknown) =>
  renderArea(<ProcessesPage rest={[]} />, { pc, topics: { procs: procs(...rows), identity: { boot_at: 1_790_000_000 } }, act: acts });
const open = async (name: string) => fireEvent.click(await screen.findByRole('button', { name: new RegExp(name) }));
const press = (name: string) => act(async () => { fireEvent.click(await screen.findByRole('button', { name, exact: true } as never)); });
const ran = (view: ReturnType<typeof show>) => view.link.ran.filter((r) => r.id !== 'power.impact');

describe('the processes', () => {
  it('lists each with its figures, under a search field whose example fits a phone', async () => {
    show([row({}), row({ pid: 101, name: 'node', unit: 'ollama.service', user: 'root', own: false })]);
    expect(await screen.findByPlaceholderText('Search')).toBeTruthy();
    // A line this long is two spans: its middle gives way where there is no room (FileName).
    expect(screen.getByRole('button', { name: /^node/ }).textContent).toContain('root, ollama.service');
    expect(screen.getAllByText('1.0 GB')).toHaveLength(2);
  });

  it('asks the PC for what he types, once he stops', async () => {
    const view = show([row({})]);
    const asked: string[] = [];
    const topic = view.link.topic.bind(view.link);
    view.link.topic = (name: string, args?: object) => { asked.push(JSON.stringify(args)); return topic(name, args); };
    fireEvent.change(await screen.findByRole('searchbox'), { target: { value: 'fire' } });
    await vi.waitFor(() => expect(asked).toContain('{"sort":"cpu","q":"fire","tree":false}'), { timeout: 2000 });
    expect(asked).not.toContain('{"sort":"cpu","q":"f","tree":false}');
  });

  it('ends his own program with proc.signal and never without asking', async () => {
    const view = show([row({})]);
    await open('firefox');
    expect((await screen.findByText('--password')).closest('p')!.textContent).toBe('/usr/bin/firefox --password ***');
    await press('End');
    expect(await screen.findByText('End firefox (pid 100) on mercy?')).toBeTruthy();
    expect(ran(view)).toHaveLength(0);
    await sayYes();
    await vi.waitFor(() => expect(ran(view)).toEqual([{ id: 'proc.signal', args: { pid: 100, start: 5000, sig: 'term' }, signed: false }]));
  });

  it('uses proc.signal_any, signed, for a program of another user', async () => {
    const view = show([row({ own: false, user: 'root' })]);
    await open('firefox');
    await press('End');
    await sayYes();
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'proc.signal_any', signed: true }));
  });

  it('a protected one opens the hold sheet with its reason and runs proc.protected', async () => {
    const why = 'The licence app and the data uploader in terminal windows stop, and nothing starts them again.';
    const view = show([row({ name: 'DOCKET-Flask_Application-5001', protect: ['danger', why] })], 'girni');
    await open('DOCKET');
    await press('End');
    expect(await askedText()).toBe(`End DOCKET-Flask_Application-5001 on girni? Colleagues work on girni. ${why}`);
    await holdToConfirm();
    await typePin();
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'proc.protected', args: { sig: 'term' } }));
  });

  it('has no End for one that is refused, and says why', async () => {
    show([row({ name: 'systemd', protect: ['refuse', 'The app itself hangs on this.'] })]);
    await open('systemd');
    expect(await screen.findByText('The app itself hangs on this.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'End' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Force end' })).toBeNull();
  });

  it('offers Force end once it is still alive after 5 s', async () => {
    const view = show([row({})]);
    await open('firefox');
    await press('End');
    await sayYes();
    await vi.waitFor(() => expect(ran(view)).toHaveLength(1));
    expect(screen.queryByRole('button', { name: 'Force end' })).toBeNull();
    const before = Date.now();
    const clock = vi.spyOn(Date, 'now').mockImplementation(() => before + 6000);
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Force end' })).toBeTruthy(), { timeout: 2500 });
    clock.mockRestore();
    await press('Force end');
    expect(await askedText()).toBe('Force end firefox (pid 100) on mercy? Work that it has not saved is lost.');
    expect(document.querySelector('dialog[open] [data-answer]')!.textContent).toBe('Force end firefox (pid 100) on mercy');
    await sayYes();
    expect(toasts.get().at(-1)).toMatchObject({ text: 'Forced firefox to end. Work that it had not saved is lost.', pc: 'mercy' });
    await vi.waitFor(() => expect(ran(view)[1]).toMatchObject({ id: 'proc.signal', args: { sig: 'kill' } }));
  });

  it('lowers its priority with proc.nice and its disk priority with proc.ionice', async () => {
    const view = show([row({ nice: 3 })]);
    await open('firefox');
    await press('Lower priority');
    await press('Lower disk priority');
    await vi.waitFor(() => expect(ran(view).map((r) => [r.id, r.args])).toEqual([
      ['proc.nice', { pid: 100, start: 5000, nice: 8 }], ['proc.ionice', { pid: 100, start: 5000, class: 'idle' }]]));
  });

  it('lowers the priority of another user with proc.nice_any and has no disk priority for it', async () => {
    const view = show([row({ own: false })]);
    await open('firefox');
    await press('Lower priority');
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'proc.nice_any', signed: true }));
    expect(screen.queryByRole('button', { name: 'Lower disk priority' })).toBeNull();
  });

  it('offers to stop the service or the container that would start it again', async () => {
    const view = show([row({ service: { unit: 'cron.service', user: false } }), row({ pid: 2, name: 'python', container: { id: 'ab'.repeat(32), name: 'cvat_server' } })]);
    await open('firefox');
    await press('Stop its service instead');
    await sayYes();
    await vi.waitFor(() => expect(ran(view)[0]).toMatchObject({ id: 'svc.system', args: { unit: 'cron.service', op: 'stop' } }));
    fireEvent.click(screen.getAllByRole('button', { name: 'Close' })[0]);
    await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    await open('python');
    await press('Stop its container instead');
    await sayYes();
    await vi.waitFor(() => expect(ran(view)[1]).toMatchObject({ id: 'container.op', args: { op: 'stop', id: 'ab'.repeat(32) } }));
  });

  it('keeps the parents of a tree together, siblings in the chosen order', () => {
    const placed = asTree([row({ pid: 1, ppid: 0, name: 'init', cpu: 0 }), row({ pid: 5, ppid: 1, name: 'a', cpu: 1 }), row({ pid: 6, ppid: 1, name: 'b', cpu: 9 }),
      row({ pid: 7, ppid: 6, name: 'c' })], 'cpu');
    expect(placed.map((p) => [p.row.name, p.depth])).toEqual([['init', 0], ['b', 1], ['c', 2], ['a', 1]]);
  });

  it('starts with the program that the address names', async () => {
    renderArea(<ProcessesPage rest={['100']} />, { topics: { procs: procs(row({})) } });
    expect((await screen.findByRole('searchbox') as HTMLInputElement).value).toBe('100');
    expect(currentPath()).toBeDefined();
  });
});
