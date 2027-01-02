import { act, screen } from '@testing-library/react';
import { afterEach, beforeEach, vi } from 'vitest';
import { QuickGrid, Screen, type AreaDef } from '../../core/index.ts';
import { setActive } from '../../core/state/visible.ts';
import { renderApp } from '../../core/testing.tsx';
import { end } from './conversation.ts';
import talk from './index.tsx';
import { FakeSocket } from './line/fakes.ts';
import { fakeSound, noSound, type Sound } from './sound/fakes.ts';
import type { FromPc, Phase, Room, TalkTopic } from './types.ts';

/** The app with this area beside stand-ins for the others, for the tests of what is seen of a conversation. */
const JABRA = { ref: 'jabra', name: 'Jabra Speak 510' };
const READY: TalkTopic = {
  ready: true, why: null, mic: JABRA, speaker: JABRA, auto: { mic: JABRA.name, speaker: JABRA.name }, mics: [JABRA], speakers: [JABRA],
  chosen: { mic: null, speaker: null }, since: null, by: null,
};
export const topic = (over: Partial<TalkTopic> = {}): TalkTopic => ({ ...READY, ...over });
export const off = (why: NonNullable<TalkTopic['why']>) => topic({ ready: false, why, mic: null, speaker: null });

const stub = (more: Partial<AreaDef>): AreaDef => ({ id: 'x', tab: 'overview', title: 'X', icon: () => null, order: 10, Page: () => null, ...more });
const overview = stub({ id: 'overview', title: 'Overview', Page: () => <Screen><QuickGrid where="overview" /></Screen> });
const claude = stub({ id: 'claude', tab: 'settings', group: 'system', title: 'Claude', order: 300, quick: [{ order: 5, Component: () => <button type="button">Claude switch</button> }] });
const soundPage = stub({ id: 'sound', tab: 'settings', group: 'devices', title: 'Sound', order: 210, search: [{ label: 'Sound', words: 'volume speaker microphone', path: ['settings', 'sound'] }] });
export const areas = [overview, claude, soundPage, talk as AreaDef];

export const BUTTON = ['mercy', 'overview'];
export const PAGE = ['mercy', 'overview', 'talk'];
/** `null`: the PC has not said anything about talking yet. */
export const show = (path = BUTTON, data: TalkTopic | null = topic(), caps: Record<string, boolean> = { talk: true }) =>
  renderApp(path, { areas, caps, topics: { talk: data ?? undefined }, act: (id) => (id === 'talk.open' ? { ticket: 'T' } : true) });
export const asked = (view: ReturnType<typeof show>) => view.link.ran.filter(({ id }) => id === 'talk.open');

export const tick = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));
export const button = (name: string) => screen.getByRole('button', { name }) as HTMLButtonElement;
export const tap = (name: string) => act(async () => { button(name).click(); });
/** "Talk", or after a conversation "Talk again": the app keeps the last one. */
export const tapTalk = () => tap(screen.queryByRole('button', { name: 'Talk again' }) ? 'Talk again' : 'Talk');
export const socket = () => FakeSocket.made.at(-1)!;
export const say = (message: FromPc) => act(async () => socket().say(message));
export const state = (phase: Phase, room: Room = 'on', weak = false) => say({ t: 'state', phase, room, weak, since: Date.now() / 1000 - 133 });
/** He taps "Talk", the ticket comes and the socket opens. */
export const call = async () => { await tapTalk(); await tick(); await act(async () => socket().open()); };
export const status = () => screen.getAllByRole('status')[0].textContent;

/** A browser with a microphone and the PC's side of `/ws/talk`, and no conversation left running afterwards. */
export function arrange(): { sound: Sound } {
  const made = {} as { sound: Sound };
  beforeEach(() => {
    vi.useFakeTimers();
    made.sound = fakeSound();
    vi.stubGlobal('WebSocket', FakeSocket);
    FakeSocket.made = [];
  });
  afterEach(() => {
    act(() => end());
    setActive(true);
    noSound();
  });
  return made;
}
