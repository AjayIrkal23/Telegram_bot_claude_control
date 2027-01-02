import type { ReactNode } from 'react';
import { Screen, useSession } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Trouble } from '../system/Trouble.tsx';
import css from './dev.module.css';

/** How far a volume slider goes. Another program can set more than the page allows; the slider then still shows where it stands. */
export const reach = (overamp: boolean, volume: number): number => Math.max(overamp ? 150 : 100, Math.round(volume * 100));

/** Where 100 % stands on a volume slider that goes further; at its end a mark would say nothing. */
export const mark = (max: number): number | undefined => (max > 100 ? 100 : undefined);

/** Whether the system of this PC has the action: what it does not have is not drawn (contracts 24). */
export function useHas(): (id: string) => boolean {
  const { actions } = useSession();
  return (id) => actions.has(id);
}

/** The PC does not answer: nothing can be asked of it now. */
export function useAway(): boolean {
  const { state } = useSession();
  return state !== 'ready' && state !== 'locked';
}

/**
 * What a PC told. While it does not answer that stays, under a line with a button that tries again, and nothing else can be pressed.
 * A page has one, and so has each of its sheets, because a sheet stands in the body of the document, outside of its page.
 */
export function Told({ children, stale, held }: { children: ReactNode; stale?: boolean; held?: boolean }) {
  const away = useAway();
  return (
    <>
      <Silent />
      <fieldset className={`${css.plain} ${stale ? css.stale : ''}`} disabled={away || held}>{children}</fieldset>
    </>
  );
}

/** A device page: what a topic says. */
export function DevicePage<T>({ title, topic, children }: { title: string; topic: string; children: (data: T) => ReactNode }) {
  const { data, error, stale, again } = useAsked<T>(topic);
  return (
    <Screen title={title}>
      {!data && <Unread error={error} again={again} />}
      {data && (
        <Told stale={stale}>
          <Trouble error={error} again={again} />
          {children(data)}
        </Told>
      )}
    </Screen>
  );
}
