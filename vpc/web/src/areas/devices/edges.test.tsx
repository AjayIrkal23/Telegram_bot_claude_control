import { act, fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import { BluetoothPage } from './BluetoothPage.tsx';
import { CamerasPage } from './CamerasPage.tsx';
import { DrivesPage } from './DrivesPage.tsx';
import { MediaPage } from './MediaPage.tsx';
import { PrintersPage } from './PrintersPage.tsx';
import { SoundPage } from './SoundPage.tsx';
import { click, press } from './testing.ts';

const drive = (over: object) => ({ id: 'by-id-usb', name: 'STICK', bus: 'usb', size: 8e9, fs: 'crypto_LUKS', mounted_at: null, removable: true, ejectable: true, poweroff: true, locked: false, system: false, ...over });
const device = (address: string, name: string, over: object = {}) => ({ address, name, icon: '', paired: false, trusted: false, connected: false, rssi: -70, battery: null, ...over });
const bt = (devices: object[]) => ({ present: true, powered: true, discoverable: false, pairable: false, scanning: false, devices });
const endpoint = (over: object = {}) => ({ ref: 'out', name: 'Analog', volume: 0.6, mute: false, default: true, hardware: true, ports: [], port: null, ...over });
const sound = (over: object = {}) => ({ server: 'x', overamp: false, sinks: [endpoint()], sources: [], streams: [], cards: [], ...over });

describe('a sheet while the PC does not answer', () => {
  it('that of a device takes nothing', async () => {
    const view = renderArea(<BluetoothPage />, { topics: { bt: bt([device('AA:00', 'Phone', { paired: true })]) } });
    await press(/^Phone/);
    const sheet = within(await screen.findByRole('dialog'));
    act(() => view.link.set({ state: 'offline' }));
    expect(sheet.getByText(/^mercy does not answer/)).toBeTruthy();
    await click(sheet.getByRole('button', { name: 'Connect' }));
    await click(sheet.getByRole('switch', { name: 'Blocked' }));
    expect(screen.queryByText('mercy is not connected.')).toBeNull();
    expect(view.link.ran).toEqual([]);
  });

  it('that of a passphrase keeps what he types, and cannot send it', async () => {
    const view = renderArea(<DrivesPage />, { topics: { drives: { rows: [drive({ locked: true })] } } });
    await press('Unlock');
    const field = screen.getByLabelText('Passphrase') as HTMLInputElement;
    fireEvent.change(field, { target: { value: 'half' } });
    act(() => view.link.set({ state: 'offline' }));
    const sheet = within(screen.getByRole('dialog'));
    expect((sheet.getByRole('button', { name: 'Unlock' }) as HTMLButtonElement).disabled).toBe(true);
    expect(sheet.getByText(/^mercy does not answer/)).toBeTruthy();
    expect([field.value, field.matches(':disabled')]).toEqual(['half', false]);
    await act(async () => { fireEvent.submit(field.closest('form')!); });
    expect(view.link.ran).toEqual([]);
  });
});

describe('a wrong passphrase', () => {
  const wrong = 'That is not the passphrase, or the drive cannot be read.';
  const type = () => fireEvent.change(screen.getByLabelText('Passphrase'), { target: { value: 'wrong' } });
  const send = () => click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Unlock' }));

  it('is said in its sheet, not over the field and the button that he needs next', async () => {
    let answer: () => unknown = () => { throw new VpcError('failed', wrong); };
    renderArea(<DrivesPage />, { topics: { drives: { rows: [drive({ locked: true })] } }, act: () => answer() });
    await press('Unlock');
    type();
    await send();
    expect(await within(screen.getByRole('dialog')).findByText(wrong)).toBeTruthy();
    expect(screen.getAllByText(wrong)).toHaveLength(1);
    answer = () => new Promise(() => {});
    await send();
    expect(screen.queryByText(wrong)).toBeNull();
  });

  it('is asked for by a locked PC only after its PIN', async () => {
    const view = renderArea(<DrivesPage />, { topics: { drives: { rows: [drive({ locked: true })] } } });
    await press('Unlock');
    type();
    await act(async () => { view.link.set({ unlocked: false }); });
    await send();
    expect(await screen.findByRole('heading', { name: 'Unlock mercy' })).toBeTruthy();
    expect(view.link.ran).toEqual([]);
  });
});

describe('what the PC can say', () => {
  it('the cameras, which it reads only once, can be asked for again', async () => {
    let broken = true;
    const cameras = () => (broken ? new VpcError('timeout', 'mercy did not answer in time.') : { rows: [{ id: 'c', name: 'Cam' }] });
    renderArea(<CamerasPage />, { topics: { cameras } });
    expect(await screen.findByText('mercy did not answer in time.')).toBeTruthy();
    broken = false;
    await press('Try again');
    expect(await screen.findByRole('button', { name: 'Take a picture' })).toBeTruthy();
  });

  it('an open container of VeraCrypt is no file system', async () => {
    renderArea(<DrivesPage />, { topics: { drives: { rows: [drive({ fs: 'crypto_TCRYPT' })] } } });
    expect(await screen.findByText('Unlocked')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Mount' })).toBeNull();
  });

  it('a player may be louder than 100 %', async () => {
    const player = { player: 'p', name: 'VLC', status: 'Playing', title: 't', artist: '', position_ms: 0, length_ms: 0, volume: 1.2, can: { next: false, previous: false, seek: true, pause: true } };
    renderArea(<MediaPage />, { topics: { media: { players: [player] } } });
    expect((await screen.findByRole('slider', { name: 'Volume' })).getAttribute('max')).toBe('120');
  });

  it('what the volume controls follows the outputs that are there now, not those of the login', async () => {
    const view = renderArea(<SoundPage />, { pc: 'girni', caps: { sound_out: false }, topics: { sound: sound() } });
    await screen.findByRole('slider', { name: 'Volume' });
    expect(screen.queryByText(/no sound card/)).toBeNull();
    act(() => view.link.tell('sound', sound({ sinks: [endpoint({ hardware: false })] })));
    expect(screen.getByText('girni has no sound card.')).toBeTruthy();
    act(() => view.link.tell('sound', sound({ sinks: [] })));
    expect(screen.queryByText(/no sound card/)).toBeNull();
    expect(screen.getByText('There is no sound output.')).toBeTruthy();
  });

  it('what is muted says so in words: a pressed button alone looks nearly like any other in the light theme', async () => {
    const streams = [{ index: 3, app: 'Player', sink: 'out', volume: 0.5, mute: true }];
    const view = renderArea(<SoundPage />, { topics: { sound: sound({ sinks: [endpoint({ mute: true })], streams }) } });
    const said = async () => (await screen.findAllByRole('slider')).map((slider) => slider.getAttribute('aria-valuetext'));
    expect(await said()).toEqual(['Muted', 'Muted']);
    act(() => view.link.tell('sound', sound({ streams: [{ ...streams[0], mute: false }] })));
    expect(await said()).toEqual(['60 %', '50 %']);
  });

  it('a picture of the camera says when it was taken', async () => {
    renderArea(<CamerasPage />, { act: () => ({ jpeg: '_9j_' }), topics: { cameras: { rows: [{ id: 'c', name: 'Cam' }] } } });
    await press('Take a picture');
    expect(await screen.findByText(/^Taken at \d\d:\d\d:\d\d\.$/)).toBeTruthy();
  });

  it('a program whose output is gone has a dash, not nothing', async () => {
    const streams = [{ index: 3, app: 'Player', sink: '', volume: 0.5, mute: false }];
    renderArea(<SoundPage />, { topics: { sound: sound({ sinks: [endpoint(), endpoint({ ref: 'b', name: 'B', default: false })], streams }) } });
    expect((await screen.findByRole('button', { name: /^Player plays on/ })).textContent).toBe('Player plays on—');
  });

  it('a print job without a name does not say its number twice', async () => {
    const jobs = [{ id: 'HP-7', title: 'HP-7', user: 'mercy', size: 1 }, { id: 'HP-8', title: 'plan.pdf', user: 'mercy', size: 1 }];
    renderArea(<PrintersPage />, { topics: { printers: { rows: [{ name: 'HP', state: 'printing', reason: '', default: true, jobs }] } } });
    expect(await screen.findAllByText(/HP-7/)).toHaveLength(1);
    expect(screen.getByText('mercy · HP-8')).toBeTruthy();
  });

  it('what has a name stands before the many near by that send only an address', async () => {
    const devices = [device('0A:1B:2C:3D:4E:5F', '0A-1B-2C-3D-4E-5F'), device('1A:1B:2C:3D:4E:5F', 'JBL Flip'), device('2A:1B:2C:3D:4E:5F', '2A-1B-2C-3D-4E-5F')];
    renderArea(<BluetoothPage />, { topics: { bt: bt(devices) } });
    const names = (await screen.findAllByRole('button', { name: /^Pair / })).map((button) => button.getAttribute('aria-label'));
    expect(names).toEqual(['Pair JBL Flip', 'Pair 0A-1B-2C-3D-4E-5F', 'Pair 2A-1B-2C-3D-4E-5F']);
  });
});
