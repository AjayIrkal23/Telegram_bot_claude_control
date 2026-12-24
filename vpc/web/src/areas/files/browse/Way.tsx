import { useLayoutEffect, useRef } from 'react';
import { useSystem } from '../../../core/index.ts';
import { keyOf, wayTo } from '../lib/refs.ts';
import type { Ref } from '../types/files.ts';
import css from './head.module.css';

/** Every folder on the way, each a button. The folders up to his home are one step. Of a long way he sees the end. `above`: without the folder itself, whose name stands beside it. */
export function Way({ at, home, onGo, above = false }: { at: Ref; home?: string; onGo: (ref: Ref) => void; above?: boolean }) {
  const { path } = useSystem();
  const box = useRef<HTMLElement>(null);
  const all = wayTo(at, path);
  const own = home ? all.findIndex(({ ref }) => ref.path === home) : -1;
  const steps = own < 0 ? all : [{ ...all[own], name: '~' }, ...all.slice(own + 1)];
  const between = path.join('~', 'x').slice(1, -1);
  useLayoutEffect(() => { if (box.current) box.current.scrollLeft = box.current.scrollWidth; }, [at.path]);
  const shown = above ? steps.slice(0, -1) : steps;
  if (!shown.length) return null;
  return (
    <nav ref={box} className={css.way} aria-label="Folder" data-sideways>
      {shown.map(({ name, ref }, i) => (
        <span key={keyOf(ref)}>
          {i > 0 && !shown[i - 1].name.endsWith(between) && <span aria-hidden="true">{between}</span>}
          <button type="button" aria-current={!above && i === steps.length - 1 ? 'location' : undefined} onClick={() => onGo(ref)}>{name}</button>
        </span>
      ))}
    </nav>
  );
}
