import { act, fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { holdToConfirm, renderArea, sayYes } from '../../core/testing.tsx';
import { CamerasPage } from './CamerasPage.tsx';
import { DrivesPage } from './DrivesPage.tsx';
import { MediaPage } from './MediaPage.tsx';
import { PrintersPage } from './PrintersPage.tsx';
import { click, evil, last, press } from './testing.ts';

describe('the page Media', () => {
  const player = { player: 'org.mpris.MediaPlayer2.test', name: 'Test', status: 'Playing', title: evil, artist: 'A', position_ms: 5000, length_ms: 200000, volume: 0.5, can: { next: true, previous: false, seek: true, pause: true } };

  it('tells the player what he tapped', async () => {
    const view = renderArea(<MediaPage />, { topics: { media: { players: [player] } } });
    await press('Pause');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'media.do', args: { player: player.player, op: 'playpause' } }));
    await press('Next');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ args: { op: 'next' } }));
    expect((screen.getByRole('button', { name: 'Previous' }) as HTMLButtonElement).disabled).toBe(true);
    expect(view.container.querySelector('img[src="x"]')).toBeNull();
  });

  it('says so when nothing plays', async () => {
    renderArea(<MediaPage />, { topics: { media: { players: [] } } });
    expect(await screen.findByText(/Nothing is playing/)).toBeTruthy();
  });
});

describe('the page Printers', () => {
  const rows = [
    { name: 'IT4R', state: 'idle', reason: '', default: true, jobs: [{ id: 'IT4R-5', title: 'a.pdf', user: 'mercy', size: 1 }] },
    { name: 'TVSE', state: 'stopped', reason: 'Unplugged or turned off', default: false, jobs: [] },
  ];
  const acts = (id: string) => (id === 'files.places' ? { rows: [{ id: 'home', path: '/home/x' }] }
    : id === 'files.list' ? { path: '/home/x', parent: '/home', total: 2, entries: [{ name: 'docs', type: 'dir' }, { name: 'a file.pdf', type: 'file' }] } : true);
  const show = () => renderArea(<PrintersPage />, { act: acts, topics: { printers: { rows } } });

  it('pauses, resumes, cancels, prints a test page, makes a default and removes', async () => {
    const view = show();
    await press('Cancel a.pdf');
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'print.cancel', args: { job: 'IT4R-5' } }));
    await click((await screen.findAllByRole('button', { name: 'Pause' }))[0]);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'print.pause', args: { printer: 'IT4R' } }));
    await press('Resume');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'print.resume', args: { printer: 'TVSE' } }));
    await click(screen.getAllByRole('button', { name: 'Test page' })[1]);
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'print.testpage', args: { printer: 'TVSE' } }));
    await press('Make default');
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'print.default', args: { printer: 'TVSE' } }));
    await click(screen.getAllByRole('button', { name: 'Remove' })[1]);
    await act(() => holdToConfirm());
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'print.remove', args: { printer: 'TVSE' } }));
    expect(screen.getByText('Add a printer on the live screen.')).toBeTruthy();
  });

  it('offers no live screen on a PC that has none, and says how to add one', async () => {
    const first = renderArea(<PrintersPage />, { pages: ['printers'], topics: { printers: { rows: [] } } });
    expect(await screen.findByText('Add it at mercy itself, or with a terminal: sudo lpadmin …')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Open the live screen' })).toBeNull();
    first.unmount();
    renderArea(<PrintersPage />, { system: 'windows', pages: ['printers'], topics: { printers: { rows } } });
    expect(await screen.findByText('Add a printer at mercy itself.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Open the live screen' })).toBeNull();
  });

  it('prints a file that he picked from the PC', async () => {
    const view = show();
    await click((await screen.findAllByRole('button', { name: 'Print a file' }))[0]);
    await press(/a file\.pdf/);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'print.file', args: { printer: 'IT4R', path: '/home/x/a file.pdf' } }));
  });
});

describe('the page Cameras', () => {
  const acts = (id: string) => (id === 'cam.snapshot' ? { jpeg: '_9j_4AAQ' } : true);

  it('takes one picture on tap and shows it, and keeps nothing', async () => {
    const view = renderArea(<CamerasPage />, { act: acts, topics: { cameras: { rows: [{ id: 'cam0', name: 'USB Camera' }] } } });
    expect(screen.queryByRole('img')).toBeNull();
    await press('Take a picture');
    const image = await screen.findByRole('img', { name: /^USB Camera/ });
    expect(image.getAttribute('src')).toBe('data:image/jpeg;base64,/9j/4AAQ');
    expect(last(view)).toMatchObject({ id: 'cam.snapshot', args: { id: 'cam0' } });
    await press('Remove the picture');
    expect(screen.queryByRole('img', { name: /^USB Camera/ })).toBeNull();
  });

  it('on a PC without a camera says so', async () => {
    renderArea(<CamerasPage />, { pc: 'girni', topics: { cameras: { rows: [] } } });
    expect(await screen.findByText('girni has no camera.')).toBeTruthy();
  });
});

describe('the page Drives', () => {
  const drive = (over: object) => ({ id: 'by-id-usb', name: 'STICK', bus: 'usb', size: 8e9, fs: 'vfat', mounted_at: '/media/x/STICK', removable: true, ejectable: true, poweroff: true, locked: false, system: false, ...over });
  const rows = [drive({}), drive({ id: 'by-id-closed', name: 'CLOSED', mounted_at: null }), drive({ id: 'by-id-luks', name: 'LOCKED', locked: true, mounted_at: null, fs: 'crypto_LUKS' }),
    drive({ id: 'by-id-sys', name: 'System disk', removable: false, system: true, mounted_at: '/', bus: 'nvme' })];
  const show = () => renderArea(<DrivesPage />, { topics: { drives: { rows } } });

  it('offers nothing for a disk of the system', async () => {
    show();
    expect(await screen.findByText(/System disk/)).toBeTruthy();
    expect(screen.getByText('7.5 GB · vfat · /')).toBeTruthy();
    expect(screen.getAllByRole('button', { name: 'Eject' })).toHaveLength(3);
  });

  it('mounts, unmounts, ejects and powers off a stick', async () => {
    const view = show();
    await click((await screen.findAllByRole('button', { name: 'Unmount' }))[0]);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'drive.unmount', args: { id: 'by-id-usb' } }));
    await press('Mount');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'drive.mount', args: { id: 'by-id-closed' } }));
    await click(screen.getAllByRole('button', { name: 'Eject' })[0]);
    expect(await screen.findByText('Eject STICK from mercy?')).toBeTruthy();
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'drive.eject' }));
    await click(screen.getAllByRole('button', { name: 'Power off' })[0]);
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'drive.poweroff' }));
  });

  it('unlocks an encrypted one with a passphrase that goes sealed', async () => {
    const view = show();
    await press('Unlock');
    fireEvent.change(screen.getByLabelText('Passphrase'), { target: { value: 'correct horse' } });
    await click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Unlock' }));
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'drive.unlock', args: { id: 'by-id-luks' }, secret: { passphrase: 'correct horse' }, signed: true }));
  });
});
