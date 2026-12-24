import { useLayoutEffect, useRef } from 'react';
import { Section } from '../../../core/index.ts';
import css from '../claude.module.css';
import { None } from '../list/None.tsx';

const NEAR = 24;                // px from the end that still count as the end

/** The last lines of a screen, as text. New ones are followed until he scrolls up to read. */
export function Output({ text, title = 'Last output' }: { text: string; title?: string }) {
  const box = useRef<HTMLPreElement>(null);
  const follows = useRef(true);
  useLayoutEffect(() => {
    if (box.current && follows.current) box.current.scrollTop = box.current.scrollHeight;
  }, [text]);
  return (
    <Section title={title}>
      {text.trim() ? (
        <pre ref={box} className={css.output} data-sideways tabIndex={0} aria-label={title}
          onScroll={({ currentTarget: { scrollTop, scrollHeight, clientHeight } }) => { follows.current = scrollHeight - clientHeight - scrollTop < NEAR; }}>{text}</pre>
      ) : <None text="Nothing on its screen yet." />}
    </Section>
  );
}
