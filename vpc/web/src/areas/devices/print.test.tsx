import { screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { b64u, concat, utf8 } from '../../core/lib/bytes.ts';
import { renderArea } from '../../core/testing.tsx';
import { VpcError } from '../../core/index.ts';
import { PrintersPage } from './PrintersPage.tsx';
import { click, last, press } from './testing.ts';

const rows = [{ name: 'IT4R', state: 'idle', reason: '', default: true, jobs: [] }];
// A name that is no UTF-8: "f\xff.pdf", and a folder "d\xfe".
const badFile = b64u(new Uint8Array([102, 255, 46, 112, 100, 102]));
const badDir = b64u(new Uint8Array([100, 254]));
const folder = (path: string, entries: object[], over: object = {}) => ({ path, parent: '/home', total: entries.length, entries, ...over });

type Lists = (args: any) => unknown;
const show = (list: Lists, options: Parameters<typeof renderArea>[1] = {}) => renderArea(<PrintersPage />, {
  topics: { printers: { rows } },
  act: (id, args) => (id === 'files.places' ? { rows: [{ id: 'home', path: '/home/x' }] } : id === 'files.list' ? list(args) : true),
  ...options,
});
const open = async () => press('Print a file');
const printed = (view: ReturnType<typeof show>) => view.link.ran.filter((r) => r.id === 'print.file').map((r) => r.args);

describe('the picker of a file to print', () => {
  it('prints a file whose name is no UTF-8 by its bytes', async () => {
    const view = show(() => folder('/home/x', [{ name: 'f?.pdf', b: badFile, type: 'file' }]));
    await open();
    await press(/f\?\.pdf/);
    await vi.waitFor(() => expect(printed(view)).toEqual([{ printer: 'IT4R', path_b: b64u(concat(utf8('/home/x/'), new Uint8Array([102, 255, 46, 112, 100, 102]))) }]));
  });

  it('walks into a folder whose name is no UTF-8 and comes back', async () => {
    const view = show((args) => (args.path_b
      ? folder('/home/x/d?', [{ name: 'a.pdf', type: 'file' }], { path_b: args.path_b, parent: '/home/x' })
      : folder(args.path, [{ name: 'd?', b: badDir, type: 'dir' }])));
    await open();
    await press(/d\?/);
    await press(/a\.pdf/);
    await vi.waitFor(() => expect(printed(view)).toHaveLength(1));
    const bytes = concat(utf8('/home/x/'), new Uint8Array([100, 254]), utf8('/a.pdf'));
    expect(printed(view)[0]).toEqual({ printer: 'IT4R', path_b: b64u(bytes) });
    const asked = view.link.ran.filter((r) => r.id === 'files.list').at(-1)!.args;
    expect(asked.path_b).toBe(b64u(concat(utf8('/home/x/'), new Uint8Array([100, 254]))));
    expect(asked.path).toBeUndefined();
  });

  it('keeps the folder on view when one cannot be opened', async () => {
    show((args) => {
      if (args.path === '/home/x/shut') throw new VpcError('refused', 'You may not look into this folder.');
      return folder('/home/x', [{ name: 'shut', type: 'dir' }, { name: 'a.pdf', type: 'file' }]);
    });
    await open();
    await press(/shut/);
    expect(await screen.findByText('You may not look into this folder.')).toBeTruthy();
    expect(screen.getByRole('button', { name: /a\.pdf/ })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Up one folder' })).toBeTruthy();
  });

  // The PC's own answer for a folder that he may not open says no name (`common/files/paths.py`).
  it('names the folder that the PC did not open', async () => {
    show((args) => {
      if (args.path === '/home/x/Invoices 2026') throw new VpcError('refused', 'No permission.', { reason: 'permission' });
      return folder('/home/x', [{ name: 'Invoices 2026', type: 'dir' }]);
    });
    await open();
    await press(/Invoices 2026/);
    expect(await screen.findByText('You may not open Invoices 2026.')).toBeTruthy();
  });

  it('enters a link that leads to a folder, and prints one that leads to a file', async () => {
    const view = show((args) => {
      if (args.path === '/home/x/to-file') throw new VpcError('not_found', 'That is not a folder.', { reason: 'gone' });
      if (args.path === '/home/x/to-folder') return folder('/home/x/to-folder', [{ name: 'in.pdf', type: 'file' }]);
      return folder('/home/x', [{ name: 'to-folder', type: 'link' }, { name: 'to-file', type: 'link' }]);
    });
    await open();
    await press(/to-file/);
    await vi.waitFor(() => expect(printed(view)).toEqual([{ printer: 'IT4R', path: '/home/x/to-file' }]));
    await open();
    await press(/to-folder/);
    expect(await screen.findByRole('button', { name: /in\.pdf/ })).toBeTruthy();
  });

  it('gets the next part of a long folder when he asks for it', async () => {
    const many = (page: number) => (page === 0 ? [{ name: 'one.pdf', type: 'file' }] : [{ name: 'two.pdf', type: 'file' }]);
    const view = show((args) => ({ path: '/home/x', parent: '/home', total: 2, entries: many(args.page) }));
    await open();
    await screen.findByRole('button', { name: /one\.pdf/ });
    expect(screen.queryByRole('button', { name: /two\.pdf/ })).toBeNull();
    await press('Show more');
    await screen.findByRole('button', { name: /two\.pdf/ });
    expect(screen.getByRole('button', { name: /one\.pdf/ })).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Show more' })).toBeNull();
    await click(screen.getByRole('button', { name: /two\.pdf/ }));
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'print.file', args: { path: '/home/x/two.pdf' } }));
  });

  it('joins a Windows path with its own slash', async () => {
    const view = show((args) => folder(args.path, [{ name: 'a.pdf', type: 'file' }], { parent: 'C:\\' }), { system: 'windows',
      act: (id, args) => (id === 'files.places' ? { rows: [{ id: 'home', path: 'C:\\Users\\x' }] } : id === 'files.list' ? folder(args.path, [{ name: 'a.pdf', type: 'file' }]) : true) });
    await open();
    await press(/a\.pdf/);
    await vi.waitFor(() => expect(printed(view)).toEqual([{ printer: 'IT4R', path: 'C:\\Users\\x\\a.pdf' }]));
  });
});
