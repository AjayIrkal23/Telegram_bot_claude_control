import { act, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import { PrintersPage } from './PrintersPage.tsx';
import { click, press } from './testing.ts';

const rows = [{ name: 'IT4R', state: 'idle', reason: '', default: true, jobs: [] }];
const folder = (path: string, entries: object[]) => ({ path, parent: '/home', total: entries.length, entries });
const show = (list: (args: any) => unknown, print: () => unknown = () => true) => renderArea(<PrintersPage />, {
  topics: { printers: { rows } },
  act: (id, args) => (id === 'files.places' ? { rows: [{ id: 'home', path: '/home/x' }] } : id === 'files.list' ? list(args) : print()),
});
const open = async () => press('Print a file');
const printed = (view: ReturnType<typeof show>) => view.link.ran.filter((r) => r.id === 'print.file').map((r) => r.args);

describe('the picker of a file to print, when something goes wrong', () => {
  it('does not print a link when the PC only cannot say where it leads', async () => {
    const view = show((args) => {
      if (args.path === '/home/x/to-shut') throw new VpcError('refused', 'No permission.', { reason: 'permission' });
      return folder('/home/x', [{ name: 'to-shut', type: 'link' }]);
    });
    await open();
    await press(/to-shut/);
    expect(await screen.findByText('You may not open to-shut.')).toBeTruthy();
    expect(printed(view)).toEqual([]);
    expect(screen.getByRole('img', { name: 'Link' })).toBeTruthy();
  });

  it('prints one file at a time, and says which one went', async () => {
    let done: (value: unknown) => void = () => {};
    const view = show(() => folder('/home/x', [{ name: 'a.pdf', type: 'file' }, { name: 'b.pdf', type: 'file' }]), () => new Promise((end) => { done = end; }));
    await open();
    await press(/a\.pdf/);
    await press(/b\.pdf/);
    expect(printed(view)).toEqual([{ printer: 'IT4R', path: '/home/x/a.pdf' }]);
    await act(async () => { done(true); });
    expect(await screen.findByText('a.pdf is with IT4R.')).toBeTruthy();
    expect(screen.queryByText('Done.')).toBeNull();
    await vi.waitFor(() => expect(screen.queryByRole('button', { name: /b\.pdf/ })).toBeNull());
  });

  it('says why a file was not printed, and keeps the folder on view', async () => {
    show(() => folder('/home/x', [{ name: 'a.zip', type: 'file' }]), () => { throw new VpcError('refused', 'IT4R does not take this kind of file.'); });
    await open();
    await press(/a\.zip/);
    expect(await screen.findByText('IT4R does not take this kind of file.')).toBeTruthy();
    const row = screen.getByRole('button', { name: /a\.zip/ });
    expect(row.matches(':disabled')).toBe(false);
  });

  it('offers another try when the connection was lost before the first folder came', async () => {
    let lost = true;
    show(() => {
      if (lost) throw new VpcError('offline', 'mercy is not connected.');
      return folder('/home/x', [{ name: 'a.pdf', type: 'file' }]);
    });
    await open();
    expect(await screen.findByText('mercy is not connected.')).toBeTruthy();
    lost = false;
    await press('Try again');
    expect(await screen.findByRole('button', { name: /a\.pdf/ })).toBeTruthy();
    expect(screen.queryByText('mercy is not connected.')).toBeNull();
  });

  it('shows no name of a file while the PC is locked, and the folder again afterwards', async () => {
    const view = show(() => folder('/home/x', [{ name: 'a.pdf', type: 'file' }]));
    await open();
    await screen.findByRole('button', { name: /a\.pdf/ });
    const sheet = within(screen.getByRole('dialog'));
    await act(async () => { view.link.set({ unlocked: false }); });
    expect(await sheet.findByRole('button', { name: 'Unlock mercy' })).toBeTruthy();
    expect(sheet.queryByText('a.pdf')).toBeNull();
    expect(sheet.queryByText('/home/x')).toBeNull();
    await act(async () => { view.link.set({ unlocked: true }); });
    expect(await sheet.findByRole('button', { name: /a\.pdf/ })).toBeTruthy();
    expect(sheet.queryByRole('button', { name: 'Unlock mercy' })).toBeNull();
  });

  it('takes nothing while the PC does not answer', async () => {
    const view = show(() => folder('/home/x', [{ name: 'a.pdf', type: 'file' }]));
    await open();
    const row = await screen.findByRole('button', { name: /a\.pdf/ });
    act(() => view.link.set({ state: 'offline' }));
    await click(row);
    expect(printed(view)).toEqual([]);
    expect(row.closest('dialog')!.textContent).toMatch(/mercy does not answer/);
    expect(screen.queryByText('mercy is not connected.')).toBeNull();
  });

  it('says so when a folder holds nothing that can be printed, and names a kept text as Files does', async () => {
    show((args) => (args.path === '/home/x/run' ? folder('/home/x/run', [{ name: 'agent.sock', type: 'other' }])
      : folder('/home/x', [{ name: 'run', type: 'dir' }, { name: '.a.txt.0a1b2c3d.vpc-part', type: 'file', kept: { of: 'a.txt', title: 'Your text of 14:31' } }])));
    await open();
    expect(await screen.findByText('Your text of 14:31')).toBeTruthy();
    expect(screen.queryByText(/vpc-part/)).toBeNull();
    await press(/run/);
    expect(await screen.findByText('Nothing here can be printed.')).toBeTruthy();
  });
});
