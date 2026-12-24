import type { ReactNode } from 'react';
import { ErrorState, Loading, Screen, useSession, useTopic, usePc } from '../../core/index.ts';
import css from './dev.module.css';

/** Whether the system of this PC has the action: what it does not have is not drawn (contracts 24). */
export function useHas(): (id: string) => boolean {
  const { actions } = useSession();
  return (id) => actions.has(id);
}

/** A device page: what a topic says, greyed with a word while the PC does not answer. */
export function DevicePage<T>({ title, topic, children }: { title: string; topic: string; children: (data: T) => ReactNode }) {
  const { data, error, stale } = useTopic<T>(topic);
  const pc = usePc();
  return (
    <Screen title={title}>
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {data && (
        <div className={stale ? css.stale : undefined}>
          {stale && <p className={css.note}>These values are old: {pc.name} is not answering.</p>}
          {error && <p className={css.warn}>{error.msg}</p>}
          {children(data)}
        </div>
      )}
    </Screen>
  );
}
