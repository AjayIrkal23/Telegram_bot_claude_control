import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import areas from './index.tsx';

const dev = (over: object) => ({ name: 'MX Keys', icon: 'input-keyboard', connected: true, paired: true, ...over });
const value = async (id: string, topic: string, data: unknown) => {
  const Value = areas.find((area) => area.id === id)!.Value!;
  const view = renderArea(<div data-testid="v"><Value /></div>, { topics: { [topic]: data } });
  const text = (await screen.findByTestId('v')).textContent;
  view.unmount();
  return text;
};

describe('what stands at the end of each row of the settings', () => {
  it('has a word for every page of the devices', () => {
    expect(areas.filter((area) => !area.Value).map((area) => area.id)).toEqual([]);
  });

  it('Bluetooth names what is connected', async () => {
    const bt = (over: object) => ({ present: true, powered: true, devices: [], ...over });
    expect(await value('bluetooth', 'bt', bt({ devices: [dev({})] }))).toBe('MX Keys');
    expect(await value('bluetooth', 'bt', bt({ devices: [dev({}), dev({ name: 'Mouse' })] }))).toBe('2 connected');
    expect(await value('bluetooth', 'bt', bt({}))).toBe('On');
    expect(await value('bluetooth', 'bt', bt({ powered: false }))).toBe('Off');
    expect(await value('bluetooth', 'bt', bt({ present: false }))).toBe('');
  });

  it('Sound says the volume of the default output', async () => {
    const sink = (over: object) => ({ default: true, mute: false, volume: 0.62, ...over });
    expect(await value('sound', 'sound', { sinks: [sink({})] })).toBe('62 %');
    expect(await value('sound', 'sound', { sinks: [sink({ mute: true })] })).toBe('Muted');
    expect(await value('sound', 'sound', { sinks: [sink({ hardware: false })] })).toBe('Dummy device');
    expect(await value('sound', 'sound', { sinks: [] })).toBe('No output');
  });

  it('Media, Printers, Cameras and Drives say what is there', async () => {
    expect(await value('media', 'media', { players: [{ status: 'Playing' }] })).toBe('Playing');
    expect(await value('media', 'media', { players: [{ status: 'Paused' }] })).toBe('Paused');
    expect(await value('media', 'media', { players: [{ status: 'Stopped' }] })).toBe('');
    expect(await value('media', 'media', { players: [] })).toBe('');
    expect(await value('printers', 'printers', { rows: [] })).toBe('None');
    expect(await value('printers', 'printers', { rows: [{ state: 'idle' }, { state: 'idle' }] })).toBe('2');
    expect(await value('printers', 'printers', { rows: [{ state: 'stopped' }, { state: 'idle' }] })).toBe('1 stopped');
    expect(await value('cameras', 'cameras', { rows: [{ id: 'a' }] })).toBe('1');
    expect(await value('drives', 'drives', { rows: [{ removable: true, system: false }, { removable: false, system: true }] })).toBe('1');
    expect(await value('drives', 'drives', { rows: [] })).toBe('None');
  });
});
