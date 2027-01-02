import { useLayoutEffect, useRef, type CSSProperties } from 'react';
import { useSystem } from '../../../core/index.ts';
import { keyOf, wayTo } from '../lib/refs.ts';
import type { Ref } from '../types/files.ts';
import css from './head.module.css';

/**
 * A way that has not the room loses whole folders at its left, and "…" stands for them: first child of `way`, then one child per folder.
 * The disk never goes alone, because "…" is wider than its sign, and the last folder never goes.
 */
export function hideLeft(way: HTMLElement): void {
  const [more, ...parts] = [...way.children] as HTMLElement[];
  more.hidden = true;
  parts.forEach((part) => { part.hidden = false; });
  for (let n = 2; n < parts.length && way.scrollWidth > way.clientWidth; n += 1) {
    more.hidden = false;
    parts.slice(0, n).forEach((part) => { part.hidden = true; });
  }
}

/** Every folder on the way, each a button. The folders up to his home are one step. Of a long way he sees the end. `above`: without the folder itself, whose name stands beside it. */
export function Way({ at, home, onGo, above = false }: { at: Ref; home?: string; onGo: (ref: Ref) => void; above?: boolean }) {
  const { path } = useSystem();
  const box = useRef<HTMLElement>(null);
  const all = wayTo(at, path);
  const own = home ? all.findIndex(({ ref }) => ref.path === home) : -1;
  const steps = own < 0 ? all : [{ ...all[own], name: '~' }, ...all.slice(own + 1)];
  const between = path.join('~', 'x').slice(1, -1);
  useLayoutEffect(() => {
    const way = box.current;
    if (!way) return undefined;
    const fit = () => hideLeft(way);
    fit();
    // In a sheet, and beside a long name, it gets its room only after this.
    const watch = new ResizeObserver(fit);
    watch.observe(way);
    return () => watch.disconnect();
  }, [at.path, home]);
  const shown = above ? steps.slice(0, -1) : steps;
  if (!shown.length) return null;
  return (
    <nav ref={box} className={css.way} style={{ '--signs': shown[0].name.length } as CSSProperties} aria-label="Folder" data-sideways>
      <button type="button" hidden aria-label="Folder further up" onClick={({ currentTarget }) => {
        const gone = [...currentTarget.parentElement!.querySelectorAll(':scope > span[hidden]')].length;
        onGo(shown[gone - 1].ref);
      }} />
      {shown.map(({ name, ref }, i) => (
        <span key={keyOf(ref)}>
          {i > 0 && !shown[i - 1].name.endsWith(between) && <span aria-hidden="true">{between}</span>}
          <button type="button" aria-current={!above && i === steps.length - 1 ? 'location' : undefined} onClick={() => onGo(ref)}>{name}</button>
        </span>
      ))}
    </nav>
  );
}
