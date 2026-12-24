import { IconChevronRight } from '@tabler/icons-react';
import { useLayoutEffect, useRef } from 'react';
import { useSystem } from '../../../core/index.ts';
import { keyOf, wayTo } from '../lib/refs.ts';
import type { Ref } from '../types/files.ts';
import css from './browse.module.css';

/** Every folder on the way, each a button. The folders up to his home are one step. Of a long way he sees the end. */
export function Way({ at, home, onGo }: { at: Ref; home?: string; onGo: (ref: Ref) => void }) {
  const { path } = useSystem();
  const box = useRef<HTMLElement>(null);
  const all = wayTo(at, path);
  const own = home ? all.findIndex(({ ref }) => ref.path === home) : -1;
  const steps = own < 0 ? all : [{ ...all[own], name: '~' }, ...all.slice(own + 1)];
  useLayoutEffect(() => { if (box.current) box.current.scrollLeft = box.current.scrollWidth; }, [at.path]);
  return (
    <nav ref={box} className={css.way} aria-label="Folder" data-sideways>
      {steps.map(({ name, ref }, i) => (
        <span key={keyOf(ref)}>
          {i > 0 && <IconChevronRight size={14} stroke={2} aria-hidden="true" />}
          <button type="button" aria-current={i === steps.length - 1 ? 'location' : undefined} onClick={() => onGo(ref)}>{name}</button>
        </span>
      ))}
    </nav>
  );
}
