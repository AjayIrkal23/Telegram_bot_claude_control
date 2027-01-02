import { useSyncExternalStore } from 'react';
import type { Link } from '../../core/types/link.ts';
import { Conversation } from './conversationRun.ts';
import type { TalkState } from './types.ts';

/** The one conversation of this app, without a page: it goes on wherever he is in it. */
let state: TalkState | null = null;
let running: Conversation | null = null;
const listeners = new Set<() => void>();

const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
const publish = (next: TalkState) => { state = next; listeners.forEach((listener) => listener()); };

/** Null until he has talked once; after an end it says why. */
export const useTalk = (): TalkState | null => useSyncExternalStore(subscribe, () => state);

/** Inside a tap. A conversation with another PC ends the present one. */
export function start(link: Link, name?: string): Promise<void> {
  if (running && !running.over) {
    if (running.pc === link.pc.name) return Promise.resolve();
    running.end();
  }
  running = new Conversation(link, name, publish);
  return running.start();
}

export const end = (): void => running?.end();
export const mute = (on: boolean): void => running?.mute(on);
export const volume = (value: number): void => running?.volume(value);
