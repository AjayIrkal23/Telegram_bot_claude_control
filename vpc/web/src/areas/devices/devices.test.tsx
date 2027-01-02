import { act, fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { QuickGrid } from '../../core/index.ts';
import { askedText, renderArea, sayYes } from '../../core/testing.tsx';
import { BluetoothPage } from './BluetoothPage.tsx';
import { stopsNote } from './bluetooth.ts';
import areas from './index.tsx';
import { SoundPage } from './SoundPage.tsx';
import { click, evil, flip, last, press } from './testing.ts';

const bt = (over: object = {}) => ({
  present: true, powered: true, discoverable: false, pairable: false, scanning: false,
  devices: [
    { address: 'AA:00', name: 'MX Keys', icon: 'input-keyboard', paired: true, trusted: true, connected: true, rssi: null, battery: 80 },
    { address: 'BB:00', name: evil, icon: 'audio-headset', paired: false, trusted: false, connected: false, rssi: -60, battery: null },
  ],
  ...over,
});
const endpoint = (over: object = {}) => ({ ref: 'out', name: 'Analog', volume: 0.6, balance: 0, mute: false, default: true, hardware: true, ports: [{ ref: 'line', name: 'Line Out', available: true }, { ref: 'phones', name: 'Headphones', available: true }], port: 'line', ...over });
const sound = (over: object = {}) => ({
  server: 'PulseAudio', overamp: false, sinks: [endpoint(), endpoint({ ref: 'hdmi', name: 'HDMI', default: false, ports: [] })], sources: [endpoint({ ref: 'mic', name: 'Mic', ports: [] })],
  streams: [{ index: 7, app: evil, sink: 'out', volume: 0.5, mute: false }], cards: [{ ref: 'card0', name: 'Card', profile: 'stereo', profiles: [{ ref: 'stereo', name: 'Stereo', available: true }, { ref: 'off', name: 'Off', available: true }] }], ...over,
});

describe('the page Bluetooth', () => {
  const show = (data = bt()) => renderArea(<BluetoothPage />, { topics: { bt: data } });

  it('names the connected keyboard before it goes off', async () => {
    const view = show();
    await flip('Bluetooth');
    expect(await askedText()).toMatch(/Turn off Bluetooth on mercy\? MX Keys stops working\./);
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'bt.power', args: { on: false } }));
    expect(stopsNote(bt({ devices: [] }))).toBe('');
    expect(stopsNote(bt({ devices: [{ name: 'A', icon: 'input-mouse', connected: true }, { name: 'B', icon: 'input-keyboard', connected: true }] }) as never)).toBe(' A and B stop working.');
  });

  it('can be made visible and searched, and pairs a found device whose name stays text', async () => {
    const view = show();
    await flip('Visible to others');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'bt.discoverable', args: { on: true } }));
    await press('Search');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'bt.scan', args: { on: true } }));
    expect(view.container.querySelector('img[src="x"]')).toBeNull();
    await press(`Pair ${evil}`);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'bt.pair', args: { address: 'BB:00' } }));
  });

  it('disconnects, trusts, blocks and forgets a paired one', async () => {
    const view = show();
    await press(/^MX Keys/);
    await press('Disconnect');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'bt.disconnect', args: { address: 'AA:00' } }));
    await flip('Trusted');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'bt.trust', args: { address: 'AA:00', on: false } }));
    await flip('Blocked');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'bt.block', args: { address: 'AA:00', on: true } }));
    await press('Forget');
    expect(await askedText()).toBe('Forget MX Keys on mercy?');
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'bt.forget' }));
  });

  it('connects one that is not connected', async () => {
    const data = bt();
    data.devices[0] = { ...data.devices[0], connected: false };
    const view = show(data);
    await press(/^MX Keys/);
    await press('Connect');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'bt.connect' }));
  });

  it('says so on a PC without an adapter', async () => {
    renderArea(<BluetoothPage />, { pc: 'girni', topics: { bt: bt({ present: false }) } });
    expect(await screen.findByText('girni has no Bluetooth adapter.')).toBeTruthy();
    expect(screen.queryByRole('switch')).toBeNull();
  });
});

describe('the page Sound', () => {
  const show = (data = sound(), options: Parameters<typeof renderArea>[1] = {}) => renderArea(<SoundPage />, { topics: { sound: data }, ...options });
  const slider = async (device: string, name: string) => within(await screen.findByRole('region', { name: `Output: ${device}` })).getByRole('slider', { name });
  const slide = async (name: string, value: number) => {
    const knob = await slider('Analog', name);
    await act(async () => { fireEvent.change(knob, { target: { value } }); fireEvent.pointerUp(knob); });
  };

  it('sets volume, balance, socket, default, mute and tests each side', async () => {
    const view = show();
    await slide('Volume', 40);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.volume', args: { kind: 'sink', ref: 'out', value: 0.4 } }));
    await slide('Balance', -25);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.balance', args: { kind: 'sink', ref: 'out', value: -0.25 } }));
    await click(screen.getByRole('button', { name: /^SocketLine Out/ }));
    await click(await screen.findByRole('radio', { name: 'Headphones' }));
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.port', args: { port: 'phones' } }));
    await press('Use HDMI');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.default', args: { kind: 'sink', ref: 'hdmi' } }));
    await press('Mute Mic');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.mute', args: { kind: 'source', ref: 'mic', on: true } }));
    await press('Test left of Analog');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.test', args: { ref: 'out', side: 'left' } }));
  });

  it('asks before it moves the microphone on his own PC', async () => {
    const view = show(sound({ sources: [endpoint({ ref: 'usb', name: 'USB', default: false, ports: [] })] }));
    await press('Use USB');
    expect(await askedText()).toMatch(/Make USB the microphone of mercy\? This changes the pinned one\./);
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.default', args: { kind: 'source', ref: 'usb' } }));
  });

  it('goes above 100 % only when that is switched on', async () => {
    const view = show();
    expect((await slider('Analog', 'Volume')).getAttribute('max')).toBe('100');
    await flip('Louder than 100 %');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.overamp', args: { on: true } }));
    act(() => view.link.tell('sound', sound({ overamp: true })));
    expect((await slider('Analog', 'Volume')).getAttribute('max')).toBe('150');
  });

  it('moves a program, shows its name as text, and changes the card profile', async () => {
    const view = show();
    await press(/plays on/);
    await click(await screen.findByRole('radio', { name: 'HDMI' }));
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.move', args: { stream: 7, sink: 'hdmi' } }));
    expect(view.container.querySelector('img[src="x"]')).toBeNull();
    await click(screen.getByRole('button', { name: /^Card/ }));
    await click(await screen.findByRole('radio', { name: 'Off' }));
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.profile', args: { card: 'card0', profile: 'off' } }));
  });

  it('keeps where a program plays on view while the move is sent', async () => {
    renderArea(<SoundPage />, { topics: { sound: sound() }, act: (id) => (id === 'sound.move' ? new Promise(() => {}) : true) });
    await press(/plays on/);
    await click(await screen.findByRole('radio', { name: 'HDMI' }));
    expect(screen.getByRole('button', { name: /plays on/ }).textContent).toContain('Analog');
  });

  it('marks 100 % only where the slider goes further', async () => {
    const view = renderArea(<SoundPage />, { topics: { sound: sound() } });
    expect((await slider('Analog', 'Volume')).parentElement!.querySelector('span')).toBeNull();
    act(() => view.link.tell('sound', sound({ overamp: true })));
    expect((await slider('Analog', 'Volume')).parentElement!.querySelector('span')).toBeTruthy();
  });

  it('on a PC without a sound card says so and offers no tone', async () => {
    show(sound({ sinks: [endpoint({ name: 'Dummy Output', hardware: false, ports: [] })], sources: [] }), { pc: 'girni', caps: { sound_out: false } });
    expect(await screen.findByText('girni has no sound card.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /^Test/ })).toBeNull();
  });
});

describe('the quick switches', () => {
  const show = (where: 'overview' | 'home', pc = 'mercy', topics: object = { bt: bt(), sound: sound() }) =>
    renderArea(<QuickGrid where={where} />, { pc, areas, topics: topics as Record<string, unknown> });

  it('have their place in the grid and on Home', () => {
    expect(areas.flatMap((a) => a.quick ?? []).map((q) => [q.order, q.home, q.needs])).toEqual([[20, 'own', ['bluetooth']], [30, 'all', undefined]]);
  });

  it('Bluetooth says what is connected and names the keyboard before it goes off; Sound mutes the default output', async () => {
    const view = show('home');
    await press(/^Bluetooth1 connected/);
    expect(await screen.findByText(/MX Keys stops working\./)).toBeTruthy();
    await press('Cancel');
    expect(view.link.ran).toEqual([]);
    await press(/^Sound60 %/);
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.mute', args: { kind: 'sink', ref: 'out', on: true } }));
  });

  it('the overview has the volume slider of the default output, Home only the mute', async () => {
    const view = show('overview');
    const knob = await screen.findByRole('slider', { name: 'Volume' });
    await act(async () => { fireEvent.change(knob, { target: { value: 30 } }); fireEvent.pointerUp(knob); });
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sound.volume', args: { kind: 'sink', ref: 'out', value: 0.3 } }));
    view.unmount();
    show('home');
    await screen.findByRole('button', { name: /^Sound60 %/ });
    expect(screen.queryByRole('slider')).toBeNull();
  });

  it('on a PC without Bluetooth there is none, and Sound says that the output is a dummy', async () => {
    show('overview', 'girni', { sound: sound({ sinks: [endpoint({ hardware: false })] }) });
    expect(screen.queryByText('Bluetooth')).toBeNull();
    expect(await screen.findByRole('button', { name: 'Open Sound' })).toBeTruthy();
  });
});
