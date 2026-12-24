import { useEffect, useRef, type KeyboardEvent } from 'react';
import { useSystem } from '../../../core/index.ts';
import css from './desk.module.css';

export type Tab = { id: string; title: string; root: boolean; busy: boolean; dead: boolean; printed: boolean };

/** A tab for each terminal: a dot while something runs in it, and a mark when it has printed something since he looked. */
export function Tabs({ tabs, active, onChoose }: { tabs: Tab[]; active: string | null; onChoose: (id: string) => void }) {
  const { root } = useSystem();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { box.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' }); }, [active, tabs.length]);
  const press = (event: KeyboardEvent) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step || event.ctrlKey) return;
    event.preventDefault();
    const at = tabs.findIndex(({ id }) => id === (event.target as HTMLElement).dataset.id);
    const next = tabs[(at + step + tabs.length) % tabs.length];
    box.current?.querySelector<HTMLElement>(`[data-id="${next.id}"]`)?.focus();
  };
  return (
    <div ref={box} className={css.tabs} role="tablist" aria-label="Open terminals" onKeyDown={press} data-sideways>
      {tabs.map(({ id, title, root: asRoot, busy, dead, printed }) => (
        <button key={id} type="button" role="tab" data-id={id} aria-selected={id === active} tabIndex={id === active ? 0 : -1} title={title} data-root={asRoot || undefined}
          onClick={() => onChoose(id)}>
          <span className={css.dot} data-busy={busy || undefined} data-dead={dead || undefined} aria-hidden="true" />
          <span className={css.name} data-cut>{title}</span>
          {asRoot && <span className={css.mark}>{root}</span>}
          {printed && <span className={css.news} role="img" aria-label="Something new" />}
          <span className="vh">{dead ? ', ended' : busy ? ', running' : ''}</span>
        </button>
      ))}
    </div>
  );
}
