import { act, fireEvent, screen, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { currentPath, go } from '../../core/state/nav.ts';
import { enterTelegram, leaveTelegram } from '../../core/testing/fakeTelegram.ts';
import { arrange, asked, BUTTON, button, call, off, PAGE, say, show, socket, state, status, tap, tick, topic } from './talkWorld.tsx';
import { stillThere } from './words.ts';

/** A conversation as the page and the line above the tabs show it. */
const world = arrange();

test('the tap starts the conversation in itself and opens the page, which says each state in plain words', async () => {
  const view = show();
  await tap('Talk');
  const { sound } = world;
  expect(sound.order.slice(0, 2)).toEqual(['getUserMedia', 'AudioContext']);
  expect(currentPath()).toEqual(PAGE);
  await tick();
  expect(asked(view).map(({ args }) => args)).toEqual([{ rtc: false }]);
  await act(async () => socket().open());
  expect(status()).toBe('Calling mercy…');
  await state('ringing');
  expect(status()).toBe('The tone is ringing at mercy.');
  expect(screen.queryByText(/A tone was played/)).toBeNull();
  await say({ t: 'volume', value: 0.6, muted: false });
  await state('open');
  expect(status()).toBe('You and the room can hear each other.');
  expect(screen.getByText('A tone was played, and a notice on the screen says that you can hear the room.')).toBeTruthy();
  expect(screen.getByText('2:13')).toBeTruthy();
  expect(screen.getByText('60 %')).toBeTruthy();
  for (const row of ['Microphone', 'Speaker']) expect(screen.getByText(row).parentElement!.textContent).toBe(`${row}Jabra Speak 510`);
  expect(screen.queryByRole('region', { name: 'Talking' })).toBeNull();      // the line above the tabs is for the other pages

  await state('open', 'muted');
  expect(status()).toBe('The room has switched its microphone off. They still hear you.');
  expect(screen.queryByText(/A tone was played/)).toBeNull();
  await state('open', 'mic_off');
  expect(status()).toBe('The microphone of mercy is muted there. They still hear you.');
  await state('open', 'unseen');
  expect(status()).toBe('mercy is locked and cannot show the notice, so its microphone is off. They still hear you.');
  await tap('Mute my microphone');
  expect(status()).toBe('mercy is locked and cannot show the notice, so its microphone is off.');
  expect(sound.streams[0].track.enabled).toBe(false);
  await state('open');
  expect(status()).toBe('Your microphone is off. You still hear the room.');
  await state('ringing');
  expect(status()).toBe('Your microphone is off.');
  await tap('Mute my microphone');
  expect(sound.streams[0].track.enabled).toBe(true);

  await state('open', 'on', true);
  expect(screen.getByText('The line is weak. Words may get lost.')).toBeTruthy();
  await say({ t: 'volume', value: 0.6, muted: true });
  expect(status()).toBe('The speaker of mercy is muted there. They cannot hear you.');
  await state('open', 'muted');
  expect(status()).toBe('The speaker and the microphone of mercy are off. Neither side hears the other.');
  expect(screen.queryByText('The line is weak. Words may get lost.')).toBeNull();
  await state('waiting', 'muted');
  expect(status()).toBe('The line is interrupted. The microphone of mercy is closed.');
});

test('the volume and "End" reach the conversation; after it the page says why it ended and offers "Talk again"', async () => {
  const view = show(PAGE);
  await call();
  await say({ t: 'volume', value: 0.6, muted: false });
  await state('open');
  const slider = screen.getByRole('slider', { name: 'Volume in the room' }) as HTMLInputElement;
  expect([slider.min, slider.max]).toEqual(['40', '100']);
  await act(async () => { fireEvent.change(slider, { target: { value: '80' } }); fireEvent.pointerUp(slider); });
  expect(socket().said).toContainEqual({ t: 'volume', value: 0.8 });
  await tap('End');
  expect(socket().said).toContainEqual({ t: 'end' });
  expect(status()).toBe('The conversation is over.');
  expect(world.sound.streams[0].track.readyState).toBe('ended');

  await call();
  await state('open');
  await say({ t: 'closed', reason: 'device' });
  expect(status()).toBe('The conversation is over. The microphone or speaker of mercy was unplugged.');
  await act(async () => view.link.tell('talk', off('no_speaker')));
  expect(button('Talk again').disabled).toBe(true);
  expect(screen.getByText('This PC has no speaker.')).toBeTruthy();
  const [before, mics] = [asked(view).length, world.sound.wanted.length];
  await tap('Talk again');
  expect([asked(view).length, world.sound.wanted.length]).toEqual([before, mics]);
  await act(async () => view.link.tell('talk', topic()));
  expect(button('Talk again').disabled).toBe(false);
});

test('on every other page one line above the tabs says with whom, opens the page and ends it', async () => {
  show(PAGE);
  await call();
  await state('open');
  await act(async () => go(BUTTON));
  const strip = () => screen.getByRole('region', { name: 'Talking' });
  expect(within(strip()).getByText('Talking with mercy, 2:13')).toBeTruthy();
  expect(screen.getByText('Talking, 2:13')).toBeTruthy();                        // and the button says it too
  expect(button('Talk').disabled).toBe(false);
  await act(async () => { within(strip()).getByRole('button', { name: /Talking with/ }).click(); });
  expect(currentPath()).toEqual(PAGE);
  expect(screen.queryByRole('region', { name: 'Talking' })).toBeNull();
  await act(async () => go(BUTTON));
  await act(async () => { within(strip()).getByRole('button', { name: 'End' }).click(); });
  expect(socket().said).toContainEqual({ t: 'end' });
  expect(screen.queryByRole('region', { name: 'Talking' })).toBeNull();
});

test('a try that he ends before the line was open was no conversation', async () => {
  show(PAGE);
  await call();
  await tap('End');
  expect(screen.queryByText(/The conversation is over/)).toBeNull();
  expect(button('Talk').disabled).toBe(false);
});

test('the button and the line above the tabs show the same time at every moment', async () => {
  show(PAGE);
  await call();
  await state('open');
  await tick(400);                                                          // the overview is drawn in the middle of a second
  await act(async () => go(BUTTON));
  const time = (words: RegExp) => screen.getByText(words).textContent!.split(', ')[1];
  for (let passed = 650; passed < 3500; passed += 250) {
    await tick(250);
    const now = `2:${13 + Math.floor(passed / 1000)}`;
    expect([time(/^Talking, /), time(/^Talking with mercy, /)]).toEqual([now, now]);
  }
});

test('after 14 minutes without a touch the page and the line above the tabs ask "Still there?"', async () => {
  show(PAGE);
  await call();
  await state('open');
  for (let second = 0; second < 14 * 60; second += 5) {
    socket().say({ t: 'state', phase: 'open', room: 'on', weak: false, since: 100 });
    await tick(5000);
  }
  const ask = 'Still there? Click to go on talking.';
  expect(screen.getByRole('alert').textContent).toBe(ask);
  await act(async () => go(BUTTON));
  const strip = within(screen.getByRole('region', { name: 'Talking' }));
  expect(strip.getByText(ask)).toBeTruthy();
  expect(strip.getByText(/^Talking with mercy/)).toBeTruthy();             // the other pages may be those of another PC
  await act(async () => { fireEvent.pointerDown(document.body); });
  expect(screen.queryByText(ask)).toBeNull();
  enterTelegram();
  expect(stillThere()).toBe('Still there? Tap to go on talking.');          // a phone
  leaveTelegram();
});
