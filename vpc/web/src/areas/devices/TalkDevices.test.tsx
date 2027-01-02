import { act, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import { VpcError } from '../../core/net/error.ts';
import { renderArea } from '../../core/testing.tsx';
import type { TalkTopic } from '../talk/types.ts';
import { SoundPage } from './SoundPage.tsx';
import { TalkDevices } from './TalkDevices.tsx';
import { click, last } from './testing.ts';

const MICS = [{ ref: 'm1', name: 'Jabra Speak 510' }, { ref: 'm2', name: 'USB Camera' }];
const SPEAKERS = [{ ref: 's1', name: 'Jabra Speak 510' }, { ref: 's2', name: 'Line Out' }];
const talk = (over: Partial<TalkTopic> = {}): TalkTopic => ({
  ready: true, why: null, mic: MICS[0], speaker: SPEAKERS[0], auto: { mic: 'Jabra Speak 510', speaker: 'Line Out' }, mics: MICS, speakers: SPEAKERS,
  chosen: { mic: null, speaker: null }, since: null, by: null, ...over,
});
const show = (data = talk(), caps: Record<string, boolean> = { talk: true }) => renderArea(<TalkDevices />, { caps, topics: { talk: data } });
const choose = async (row: string, option: string) => {
  await click(screen.getByRole('button', { name: new RegExp(row) }));
  await click(screen.getByRole('radio', { name: option }));
};

test('two choices, each with "By itself" and what that would take', () => {
  show();
  expect(screen.getByRole('region', { name: 'Talking' })).toBeTruthy();
  expect(screen.getByRole('button', { name: /Microphone for talking/ }).textContent).toContain('By itself (Jabra Speak 510)');
  expect(screen.getByRole('button', { name: /Speaker for talking/ }).textContent).toContain('By itself (Line Out)');
});

test('a choice goes with the other one, and "By itself" goes without its argument', async () => {
  const view = show(talk({ chosen: { mic: null, speaker: 's2' } }));
  await choose('Microphone for talking', 'USB Camera');
  expect(last(view)).toMatchObject({ id: 'talk.devices', args: { mic: 'm2', speaker: 's2' } });
  await act(async () => view.link.tell('talk', talk({ chosen: { mic: 'm2', speaker: 's2' } })));
  await choose('Speaker for talking', 'By itself (Line Out)');
  expect(last(view)!.args).toEqual({ mic: 'm2' });
});

test('a second choice before the PC has shown the first takes the first along, and afterwards the PC counts again', async () => {
  const view = show();
  await choose('Microphone for talking', 'USB Camera');
  await choose('Speaker for talking', 'Line Out');
  expect(view.link.ran.filter(({ id }) => id === 'talk.devices').map(({ args }) => args)).toEqual([{ mic: 'm2' }, { mic: 'm2', speaker: 's2' }]);
  await act(async () => view.link.tell('talk', talk({ chosen: { mic: 'm2', speaker: 's2' } })));
  await act(async () => view.link.tell('talk', talk({ chosen: { mic: null, speaker: 's2' } })));       // changed on another device
  await choose('Speaker for talking', 'By itself (Line Out)');
  expect(last(view)!.args).toEqual({});
});

test('a choice that the PC refused is not sent along the next time', async () => {
  const view = renderArea(<TalkDevices />, { caps: { talk: true }, topics: { talk: talk() }, act: (_, args) => {
    if (args.mic) throw new VpcError('failed', 'The microphone is gone.');
    return true;
  } });
  await choose('Microphone for talking', 'USB Camera');
  await choose('Speaker for talking', 'Line Out');
  expect(last(view)!.args).toEqual({ speaker: 's2' });
});

test('a choice made on another device before the PC showed this one is not taken back by the next', async () => {
  const view = show();
  await choose('Microphone for talking', 'USB Camera');
  await act(async () => view.link.tell('talk', talk({ chosen: { mic: 'm1', speaker: null } })));      // the other one won
  await choose('Speaker for talking', 'Line Out');
  expect(last(view)!.args).toEqual({ mic: 'm1', speaker: 's2' });
});

test('two quick choices that are both refused leave nothing behind', async () => {
  const fail: (() => void)[] = [];
  let slow = true;
  const view = renderArea(<TalkDevices />, { caps: { talk: true }, topics: { talk: talk() }, act: () => (slow
    ? new Promise((_, reject) => fail.push(() => reject(new VpcError('failed', 'The microphone is gone.')))) : true) });
  await choose('Microphone for talking', 'USB Camera');
  await choose('Speaker for talking', 'Line Out');
  await act(async () => fail.forEach((no) => no()));
  slow = false;
  await choose('Speaker for talking', 'Line Out');
  expect(last(view)!.args).toEqual({ speaker: 's2' });
});

test('a saved device that is unplugged is named as such and can be given up', async () => {
  const view = show(talk({ chosen: { mic: 'gone', speaker: null } }));
  expect(screen.getByRole('button', { name: /Microphone for talking/ }).textContent).toContain('Not plugged in');
  await choose('Microphone for talking', 'By itself (Jabra Speak 510)');
  expect(last(view)!.args).toEqual({});
});

test('without a real microphone and speaker, or without the parts for sound, there is no section', () => {
  for (const [data, caps] of [[talk({ mics: [] }), { talk: true }], [talk({ speakers: [] }), { talk: true }], [talk(), { talk: false }]] as const) {
    const view = show(data, caps);
    expect(screen.queryByText('Talking')).toBeNull();
    view.unmount();
  }
});

test('the Sound page draws it after the inputs', () => {
  const endpoint = { ref: 'mic', name: 'USB Camera Analog Stereo', volume: 1, mute: false, default: true, hardware: true, ports: [], port: '' };
  renderArea(<SoundPage />, { caps: { talk: true }, topics: { talk: talk(), sound: { sinks: [], sources: [endpoint], streams: [], cards: [], overamp: false } } });
  const titles = screen.getAllByRole('heading', { level: 2 }).map((one) => one.textContent);
  expect(titles).toEqual(['Input: USB Camera Analog Stereo', 'Talking']);
});
