import { act, renderHook } from '@testing-library/react';
import { inject, vi } from 'vitest';
import { startApp } from '../../core/state/app.ts';
import { setActive } from '../../core/state/visible.ts';
import { FakeLink } from '../../core/testing/fakeLink.ts';
import { end, start, useTalk } from './conversation.ts';
import { FakeSocket } from './line/fakes.ts';
import { fakeSound, noSound } from './sound/fakes.ts';
import type { FromPc, Phase } from './types.ts';

/** The app with two PCs, a browser with a microphone, and the PC's side of `/ws/talk`, for the tests of a conversation. */
export function world(answer: (args: { again?: boolean }) => unknown = () => undefined) {
  vi.useFakeTimers();
  const sound = fakeSound();
  vi.stubGlobal('WebSocket', FakeSocket);
  FakeSocket.made = [];
  const { pcs, actions } = inject('registry');
  let tickets = 0;
  const links = pcs.map((pc) => new FakeLink(pc, {
    actions: actions[pc.name], caps: { talk: true },
    act: (id, args) => {
      sound.order.push(id);
      return answer(args) ?? { ticket: `ticket ${++tickets}` };
    },
  }));
  startApp({ pc: pcs[0].name, build: 'test', bot: 'test_bot', caa: true, pcs }, links, []);
  const [link, other] = links;
  const talk = renderHook(() => useTalk());
  const tick = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));
  const socket = () => FakeSocket.made.at(-1)!;
  const say = (message: FromPc) => act(async () => socket().say(message));
  const state = (phase: Phase, more: Partial<Extract<FromPc, { t: 'state' }>> = {}) => say({ t: 'state', phase, room: 'on', weak: false, since: 100, ...more });
  return {
    sound, link, other, tick, say, state, socket,
    /** What `useTalk` gives now. */
    get now() { return talk.result.current!; },
    get sockets() { return FakeSocket.made.length; },
    /** The arguments of every `talk.open` of the first PC. */
    get asked() { return link.ran.filter(({ id }) => id === 'talk.open').map(({ args }) => args); },
    /** He taps "Talk"; the socket of the line opens. */
    async call(to = link) {
      await act(async () => { void start(to, 'Ajay'); });
      await tick();
      await act(async () => socket().open());
    },
    /** The newest socket opens, after the app dialled by itself. */
    open: () => act(async () => socket().open()),
    /** The app is put away, or he is back. */
    async visible(on: boolean) {
      await act(async () => setActive(on));
      await tick();
    },
    run: (what: () => void) => act(async () => what()),
  };
}

export function leave(): void {
  act(() => end());
  setActive(true);
  noSound();
}
