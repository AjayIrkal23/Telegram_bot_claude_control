import { act, fireEvent, screen, within } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { VpcError } from '../../core/net/error.ts';
import { openSearch } from '../../core/search/open.ts';
import { SearchPage } from '../../core/search/SearchPage.tsx';
import { currentPath } from '../../core/state/nav.ts';
import { renderArea } from '../../core/testing.tsx';
import { enterTelegram, leaveTelegram } from '../../core/testing/fakeTelegram.ts';
import { Late } from '../overview/testing/late.tsx';
import { end } from './conversation.ts';
import { TalkPage } from './TalkPage.tsx';
import { areas, arrange, asked, BUTTON, button, off, PAGE, show, status, tap, tapTalk, tick, topic } from './talkWorld.tsx';
import type { TalkState } from './types.ts';
import { overText } from './words.ts';

const world = arrange();

// --- no conversation yet: these stand first, because the last one stays in the app for good

test('the button says in one line why it is grey, and a tap on it does nothing at all', async () => {
  const view = show(BUTTON, null);
  const grey = async (line: string) => {
    expect(button('Talk').disabled).toBe(true);
    expect(button('Talk').nextElementSibling!.textContent).toBe(line);
    await tap('Talk');
    expect(currentPath()).toEqual(BUTTON);
  };
  await grey('');
  for (const [data, line] of [
    [off('none'), 'This PC has no microphone and speaker.'],
    [off('no_mic'), 'This PC has no microphone.'],
    [off('no_speaker'), 'This PC has no speaker.'],
    [off('nobody'), 'Nobody is logged in at this PC.'],
    [topic({ by: 'another', since: new Date(2026, 11, 25, 14, 5).getTime() / 1000 }), 'In use since 14:05.'],
  ] as const) {
    await act(async () => view.link.tell('talk', data));
    await grey(line);
  }
  expect(view.link.ran).toEqual([]);
  expect(world.sound.order).toEqual([]);
  // a device that is plugged in turns it on by itself, and a conversation of this device does not count as another's
  await act(async () => view.link.tell('talk', topic({ by: 'test', since: 5, speaker: { ref: 'bar', name: 'Sound bar' } })));
  expect(button('Talk').disabled).toBe(false);
  expect(button('Talk').nextElementSibling!.textContent).toBe('Sound bar');       // the loudspeaker, not the microphone
});

test('a PC that does not answer, or whose devices it could not read, says so in that line too', async () => {
  // On the page "Talk": the overview of a PC that does not answer is replaced as a whole.
  const view = show(PAGE, null);
  const grey = () => [button('Talk').disabled, button('Talk').nextElementSibling!.textContent];
  await act(async () => view.link.tell('talk', new VpcError('failed', 'PipeWire does not answer.')));
  expect(grey()).toEqual([true, 'PipeWire does not answer.']);
  await act(async () => view.link.tell('talk', new VpcError('failed', '')));
  expect(grey()).toEqual([true, 'The microphone and speaker of this PC could not be read.']);
  await act(async () => view.link.set({ state: 'offline' }));
  expect(grey()[0]).toBe(true);
  expect(grey()[1]).toMatch(/^mercy does not answer/);
  const retry = vi.spyOn(view.link, 'retry').mockResolvedValue();
  await tap('Try now');
  expect(retry).toHaveBeenCalledOnce();
});

test('the page opened while the PC is away says that it does not answer: whether it can talk is not known', async () => {
  const view = renderArea(<Late><TalkPage /></Late>);
  await act(async () => view.link.set({ state: 'offline' }));
  expect(screen.getByText('mercy does not answer.')).toBeTruthy();
  expect(button('Try now')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Talk' })).toBeNull();
});

test('it is the first quick switch', () => {
  show();
  const all = within(screen.getByRole('group', { name: 'Quick switches' })).getAllByRole('button').map((one) => one.textContent);
  expect(all).toEqual(['Talk', 'Claude switch']);
});

test('without the parts for sound there is no button', () => {
  show(BUTTON, topic(), {});
  expect(screen.queryByRole('button', { name: 'Talk' })).toBeNull();
});

test('the page that the search opens starts nothing by itself, and is grey like the button on the overview', async () => {
  const view = show(PAGE, off('none'));
  await tick(1000);
  expect(button('Talk').disabled).toBe(true);
  expect(screen.getByText('This PC has no microphone and speaker.')).toBeTruthy();
  await tap('Talk');
  expect([view.link.ran, world.sound.order]).toEqual([[], []]);
  await act(async () => view.link.tell('talk', topic()));
  expect(button('Talk').disabled).toBe(false);
  await act(async () => view.link.set({ state: 'offline' }));                 // what it said before counts no more
  expect(button('Talk').disabled).toBe(true);
  expect(screen.queryByText('Jabra Speak 510')).toBeNull();
});

test('a search for "talk" leads to the page Talk; the devices for it lead to Sound', async () => {
  renderArea(<SearchPage />, { areas, caps: { talk: true }, act: () => true });
  await act(async () => openSearch());
  await act(async () => { fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'talk' } }); });
  const labels = screen.getAllByRole('listitem').map((one) => one.querySelector('b')!.textContent);
  expect(labels[0]).toBe('Talk');
  expect(labels).toContain('Devices for talking');
  expect(labels).not.toContain('Talk with the room');
  await act(async () => { fireEvent.click(screen.getAllByRole('button', { name: /^Talk/ })[0]); });
  expect(currentPath()).toEqual(PAGE);
});

// --- what this device could not do, and the words of each end

test('while this device asks for the microphone, the page says so and the PC is not asked yet', async () => {
  const view = show(PAGE);
  vi.spyOn(navigator.mediaDevices, 'getUserMedia').mockReturnValue(new Promise(() => {}));      // he has not answered yet
  await tapTalk();
  await tick();
  expect(status()).toBe('Allow the microphone to talk.');
  expect(asked(view)).toEqual([]);
});

test('a refused microphone says where to allow it; in Telegram it leads to the browser', async () => {
  world.sound.deny = 'NotAllowedError';
  const view = show(PAGE);
  await tapTalk();
  await tick();
  expect(status()).toBe('The microphone is blocked for this page. Allow it in the settings of the browser.');
  expect(screen.queryByRole('button', { name: 'Open in the browser' })).toBeNull();
  expect(button('Talk').disabled).toBe(false);                                 // nothing began, so it is not "Talk again"
  expect(asked(view)).toEqual([]);
  view.unmount();

  enterTelegram();
  try {
    const openLink = vi.fn();
    Object.assign(window.Telegram!.WebApp!, { openLink });
    show(PAGE);
    expect(status()).toBe('Telegram did not allow the microphone. Allow it for this bot, or talk in your browser.');
    await tap('Open in the browser');
    expect(openLink).toHaveBeenCalledWith('https://pc.docketrun.in/?pc=mercy&view=overview');
  } finally {
    act(() => end());
    leaveTelegram();
  }
});

test('in Telegram the PC is told his first name, cut to 40 characters', async () => {
  enterTelegram();
  try {
    window.Telegram!.WebApp!.initDataUnsafe.user!.first_name = 'A'.repeat(45);
    const view = show(PAGE);
    await tapTalk();
    await tick();
    expect(asked(view)[0].args).toMatchObject({ name: 'A'.repeat(40) });
  } finally {
    act(() => end());
    leaveTelegram();
  }
});

test('every other end has its own words', () => {
  const said = (over: NonNullable<TalkState['over']>) => overText(over, 'girni', true);
  const after = 'The conversation is over.';
  expect([said('ended'), said('moved')]).toEqual([after, after]);
  expect(overText('no_tone', 'girni', false)).toBe('girni could not play the tone, so its microphone stayed closed.');      // the line was never open
  expect(said('ended_here')).toBe(`${after} It was ended at girni. For 2 minutes its microphone stays off until somebody there switches it on.`);
  expect(said('no_tone')).toBe(`${after} girni could not play the tone, so its microphone stayed closed.`);
  expect(said('no_notice')).toBe(`${after} girni cannot show the notice, so its microphone stayed closed.`);
  expect(said('paused')).toBe(`${after} The app was in the background for a minute.`);
  expect(said('lost')).toBe(`${after} The line to girni was lost.`);
  expect(said('quiet')).toBe(`${after} You did not touch the app for 15 minutes.`);
  expect(said('failed')).toBe(`${after} The sound of girni stopped.`);
  expect(said('no_microphone')).toBe('This device has no microphone.');
  expect(said('old_browser')).toBe('This browser cannot send your voice. On an iPhone it needs iOS 26.');
  expect(said('microphone_gone')).toBe('This device took the microphone away.');
});
