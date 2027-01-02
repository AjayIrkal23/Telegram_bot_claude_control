import { act, fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { QuickGrid, VpcError } from '../../core/index.ts';
import { BluetoothPage } from './BluetoothPage.tsx';
import { CamerasPage } from './CamerasPage.tsx';
import { DrivesPage } from './DrivesPage.tsx';
import areas from './index.tsx';
import { MediaPage } from './MediaPage.tsx';
import { PrintersPage } from './PrintersPage.tsx';
import { SoundPage } from './SoundPage.tsx';
import { click, press } from './testing.ts';

const drive = (over: object) => ({ id: 'by-id-usb', name: 'STICK', bus: 'usb', size: 8e9, fs: 'vfat', mounted_at: null, removable: true, ejectable: true, poweroff: true, locked: false, system: false, ...over });
const bt = { present: true, powered: true, discoverable: false, pairable: false, scanning: false, devices: [] };
const endpoint = (over: object = {}) => ({ ref: 'out', name: 'Analog', volume: 0.6, mute: false, default: true, hardware: true, ports: [], port: null, ...over });
const sound = (over: object = {}) => ({ server: 'x', overamp: false, sinks: [endpoint()], sources: [], streams: [], cards: [], ...over });

describe('a PC that does not answer', () => {
  it('keeps the last values, says so, and takes nothing', async () => {
    const view = renderArea(<BluetoothPage />, { topics: { bt } });
    const toggle = await screen.findByRole('switch', { name: 'Bluetooth' });
    expect(screen.queryByText(/does not answer/)).toBeNull();
    expect((toggle.closest('fieldset') as HTMLFieldSetElement).disabled).toBe(false);
    act(() => view.link.set({ state: 'offline' }));
    expect(screen.getByText(/^mercy does not answer/)).toBeTruthy();
    expect((toggle.closest('fieldset') as HTMLFieldSetElement).disabled).toBe(true);
    await click(toggle);
    expect(view.link.ran).toEqual([]);
  });

  it('says what went wrong with a reading, without claiming that the PC is silent', async () => {
    const view = renderArea(<BluetoothPage />, { topics: { bt } });
    await screen.findByRole('switch', { name: 'Bluetooth' });
    act(() => view.link.tell('bt', new VpcError('failed', 'Bluetooth does not answer.')));
    expect(screen.getByText('Bluetooth does not answer.')).toBeTruthy();
    expect(screen.queryByText(/mercy does not answer/)).toBeNull();
  });
});

describe('the drives that cannot be opened', () => {
  const show = (rows: object[]) => renderArea(<DrivesPage />, { topics: { drives: { rows } } });

  it('offers no Mount for an unlocked container that holds no file system', async () => {
    show([drive({ name: 'SECRET', fs: 'crypto_LUKS' })]);
    expect(await screen.findByText('Unlocked')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Mount' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Unlock' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Eject' })).toBeTruthy();
  });

  it('offers no Mount for a stick with nothing on it', async () => {
    show([drive({ name: 'BLANK', fs: '' })]);
    expect(await screen.findByText('Nothing to open')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Mount' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Power off' })).toBeTruthy();
  });

  it('works on one passphrase at a time', async () => {
    let done: (value: unknown) => void = () => {};
    const view = renderArea(<DrivesPage />, { topics: { drives: { rows: [drive({ locked: true, fs: 'crypto_LUKS' })] } }, act: () => new Promise((end) => { done = end; }) });
    await press('Unlock');
    const field = screen.getByLabelText('Passphrase');
    fireEvent.change(field, { target: { value: 'x' } });
    const button = within(screen.getByRole('dialog')).getByRole('button', { name: 'Unlock' });
    await click(button);
    expect(button.getAttribute('aria-busy')).toBe('true');
    await act(async () => { fireEvent.submit(field.closest('form')!); });
    expect(view.link.ran.filter((r) => r.id === 'drive.unlock')).toHaveLength(1);
    await act(async () => { done(true); });
  });
});

describe('small things that have to be right', () => {
  it('writes a long film with its hours', async () => {
    const player = { player: 'p', name: 'Films', status: 'Playing', title: 't', artist: '', position_ms: 4_000_000, length_ms: 7_205_000, volume: null, can: { next: false, previous: false, seek: true, pause: true } };
    renderArea(<MediaPage />, { topics: { media: { players: [player] } } });
    expect(await screen.findByText('1:06:40 / 2:00:05')).toBeTruthy();
  });

  it('keeps the slider right when a device stands above 100 % although that is off', async () => {
    renderArea(<SoundPage />, { topics: { sound: sound({ sinks: [endpoint({ volume: 1.25 })] }) } });
    const knob = await screen.findByRole('slider', { name: 'Volume' });
    expect(knob.getAttribute('max')).toBe('125');
  });

  it('does the same for the slider of the overview', async () => {
    renderArea(<QuickGrid where="overview" />, { areas, topics: { bt, sound: sound({ sinks: [endpoint({ volume: 1.25 })] }) } });
    expect((await screen.findByRole('slider', { name: 'Volume' })).getAttribute('max')).toBe('125');
  });

  it('says that there is no microphone', async () => {
    renderArea(<SoundPage />, { topics: { sound: sound() } });
    expect(await screen.findByText('There is no microphone.')).toBeTruthy();
  });

  it('mutes with a button that says so and is pressed while muted', async () => {
    const streams = [{ index: 3, app: 'Player', sink: 'out', volume: 0.5, mute: false }];
    const view = renderArea(<SoundPage />, { topics: { sound: sound({ sources: [endpoint({ ref: 'mic', name: 'Mic', mute: true })], streams }) } });
    const muted = await screen.findByRole('button', { name: 'Mute Mic' });
    expect(muted.textContent).toBe('Mute');
    expect(muted.getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByRole('button', { name: 'Mute Player' }).getAttribute('aria-pressed')).toBe('false');
    await click(muted);
    await vi.waitFor(() => expect(view.link.ran.at(-1)).toMatchObject({ id: 'sound.mute', args: { kind: 'source', ref: 'mic', on: false } }));
  });

  it('opens the live screen for a new printer', async () => {
    renderArea(<PrintersPage />, { topics: { printers: { rows: [] } } });
    expect(await screen.findByRole('button', { name: 'Open the live screen' })).toBeTruthy();
  });

  it('forgets a picture of the camera when the PC is locked', async () => {
    const view = renderArea(<CamerasPage />, { act: () => ({ jpeg: '_9j_4AAQ' }), topics: { cameras: { rows: [{ id: 'c', name: 'Cam' }] } } });
    await press('Take a picture');
    await screen.findByRole('img', { name: /^Cam/ });
    act(() => view.link.set({ unlocked: false }));
    await vi.waitFor(() => expect(screen.queryByRole('img', { name: /^Cam/ })).toBeNull());
  });
});
