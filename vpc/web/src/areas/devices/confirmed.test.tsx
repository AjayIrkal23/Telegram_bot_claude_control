import { act, fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { QuickGrid } from '../../core/index.ts';
import { renderArea } from '../../core/testing.tsx';
import { BluetoothPage } from './BluetoothPage.tsx';
import areas from './index.tsx';
import { MediaPage } from './MediaPage.tsx';
import { PrintersPage } from './PrintersPage.tsx';
import { SoundPage } from './SoundPage.tsx';
import { press } from './testing.ts';

const bt = (over: object = {}) => ({ present: true, powered: true, discoverable: false, pairable: false, scanning: false, devices: [], ...over });
const sound = (volume: number) => ({
  server: 'x', overamp: false, sources: [], streams: [], cards: [], sinks: [{ ref: 'out', name: 'Analog', volume, mute: false, default: true, hardware: true, ports: [], port: null }],
});
const settle = () => act(() => new Promise((done) => { setTimeout(done, 60); }));
const slide = async (value: number) => {
  const knob = await screen.findByRole('slider', { name: 'Volume' });
  await act(async () => { fireEvent.change(knob, { target: { value } }); fireEvent.pointerUp(knob); });
};
const volume = () => (screen.getByRole('slider', { name: 'Volume' }) as HTMLInputElement).value;

// The PC reads a device again only every 1 to 5 seconds, so after its answer the page has the old value for so long.
describe('until the PC has looked again', () => {
  it('a slider stays where he let it go', async () => {
    const view = renderArea(<SoundPage />, { topics: { sound: sound(0.6) } });
    await slide(80);
    await vi.waitFor(() => expect(view.link.ran.at(-1)).toMatchObject({ id: 'sound.volume', args: { value: 0.8 } }));
    await settle();
    expect(volume()).toBe('80');
    act(() => view.link.tell('sound', sound(0.8)));
    await settle();
    expect(volume()).toBe('80');
  });

  it('the slider of the overview does too', async () => {
    renderArea(<QuickGrid where="overview" />, { areas, topics: { bt: bt(), sound: sound(0.6) } });
    await slide(80);
    await settle();
    expect(volume()).toBe('80');
  });

  it('a switch works on, and then stands where the PC says', async () => {
    const view = renderArea(<BluetoothPage />, { topics: { bt: bt() } });
    const toggle = await screen.findByRole('switch', { name: 'Visible to others' });
    await act(async () => { fireEvent.click(toggle); });
    await settle();
    expect(toggle.getAttribute('aria-busy')).toBe('true');
    act(() => view.link.tell('bt', bt({ discoverable: true })));
    await vi.waitFor(() => expect(toggle.getAttribute('aria-busy')).toBeNull());
    expect(toggle.getAttribute('aria-checked')).toBe('true');
  });

  it('a second tap on Pause does not start the music again, and Next can be tapped quickly', async () => {
    const player = { player: 'p', name: 'Films', status: 'Playing', title: 't', artist: '', position_ms: 0, length_ms: 0, volume: null, can: { next: true, previous: true, seek: true, pause: true } };
    const view = renderArea(<MediaPage />, { topics: { media: { players: [player] } } });
    for (const name of ['Pause', 'Pause', 'Next', 'Next']) {
      await press(name);
      await settle();
    }
    expect(view.link.ran.map((r) => r.args.op)).toEqual(['playpause', 'next', 'next']);
  });

  it('a printer that is paused offers Resume, never Pause a second time', async () => {
    const rows = (state: string) => ({ rows: [{ name: 'IT4R', state, reason: '', default: true, jobs: [] }] });
    const view = renderArea(<PrintersPage />, { topics: { printers: rows('idle') } });
    await press('Pause');
    await settle();
    expect(screen.getByRole('button', { name: 'Pause' }).getAttribute('aria-busy')).toBe('true');
    act(() => view.link.tell('printers', rows('stopped')));
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Resume' }).getAttribute('aria-busy')).toBeNull());
  });

  it('a refusal goes back at once', async () => {
    renderArea(<SoundPage />, { topics: { sound: sound(0.6) }, act: () => { throw new Error('no'); } });
    await slide(80);
    await vi.waitFor(() => expect(volume()).toBe('60'));
  });

  it('it does not wait for ever for a change that was none', async () => {
    renderArea(<SoundPage />, { topics: { sound: sound(0.6) } });
    await slide(80);
    await vi.waitFor(() => expect(volume()).toBe('60'), { timeout: 4000 });
  });
});
