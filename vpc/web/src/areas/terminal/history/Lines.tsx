import { useEffect, useImperativeHandle, useLayoutEffect, useRef, useState, type ReactNode, type Ref } from 'react';
import type { Found } from '../types/term.ts';
import css from './history.module.css';
import { aside } from './search.ts';

const AROUND = 30;

export type LinesHandle = {
  /** Brings a line into the middle, and the place in it from `from` to `to` into view; without one the left edge. Without `to` a word's room. */
  show(line: number, from?: number, to?: number): void;
  /** Whether the line is on view. */
  sees(line: number): boolean;
  /** Back to the left edge. */
  left(): void;
  /** So many lines have come above what he sees: he goes on seeing it. */
  shift(lines: number): void;
  end(): void;
  /** The first line that is on view. */
  top(): number;
  /** For the arrow keys and Page up. No phone opens its keyboard for it. */
  focus(): void;
};
export type LinesProps = {
  lines: string[]; found: Found[]; now: Found | null; prompts: ReadonlySet<number>; label: string;
  /** He scrolls: whether he stands at the beginning, at the end, or in between. */
  onPlace: (place: 'start' | 'end' | 'between') => void; ref: Ref<LinesHandle>;
};

/** The history as text that can be marked. Of 10,000 lines only those on view are drawn, and those that he has marked, or the mark would be lost. */
export function Lines({ lines, found, now, prompts, label, onPlace, ref }: LinesProps) {
  const box = useRef<HTMLDivElement>(null);
  const [row, setRow] = useState(18);
  const [view, setView] = useState({ from: 0, to: 100 });
  const [held, setHeld] = useState<{ from: number; to: number } | null>(null);
  const places = useRef(onPlace);
  places.current = onPlace;

  const look = () => {
    const { scrollTop, clientHeight, scrollHeight } = box.current!;
    const from = Math.max(0, Math.floor(scrollTop / row) - AROUND);
    const to = Math.ceil((scrollTop + (clientHeight || 600)) / row) + AROUND;
    setView((old) => (old.from === from && old.to === to ? old : { from, to }));
    places.current(scrollTop + clientHeight >= scrollHeight - row ? 'end' : scrollTop < row * 20 ? 'start' : 'between');
  };
  // The height of a row is what the font makes of it. All of them have the same one.
  useLayoutEffect(() => {
    const element = box.current!;
    const measure = () => { const height = element.querySelector('[data-measure]')?.getBoundingClientRect().height; if (height) setRow(height); };
    measure();
    const watch = new ResizeObserver(() => { measure(); look(); });
    watch.observe(element);
    return () => watch.disconnect();
  }, []);
  useLayoutEffect(look, [row, lines]);

  const rowOf = (node: Node | null): number | null => {
    const element = (node instanceof Element ? node : node?.parentElement)?.closest<HTMLElement>('[data-line]');
    return element && box.current!.contains(element) ? Number(element.dataset.line) : null;
  };
  useEffect(() => {
    const changed = () => {
      const selection = document.getSelection();
      const [a, b] = selection?.isCollapsed ? [null, null] : [rowOf(selection?.anchorNode ?? null), rowOf(selection?.focusNode ?? null)];
      setHeld(a === null || b === null ? null : { from: Math.min(a, b), to: Math.max(a, b) });
    };
    document.addEventListener('selectionchange', changed);
    return () => document.removeEventListener('selectionchange', changed);
  }, []);

  useImperativeHandle(ref, () => ({
    show(line, from = 0, to = from + 20) {
      const element = box.current!;
      element.scrollTop = Math.max(0, line * row - element.clientHeight / 2);
      const letter = (element.querySelector('[data-measure]')?.getBoundingClientRect().width ?? 0) / 10;
      // 16: the room at both sides of a line, as `.lines` has it.
      element.scrollLeft = aside(element.scrollLeft, element.clientWidth, from * letter, to * letter + 16);
      look();
    },
    sees: (line) => line * row >= box.current!.scrollTop && (line + 1) * row <= box.current!.scrollTop + box.current!.clientHeight,
    left() { box.current!.scrollLeft = 0; },
    shift(by) { box.current!.scrollTop += by * row; look(); },
    end() { box.current!.scrollTop = box.current!.scrollHeight; look(); },
    top: () => Math.round(box.current!.scrollTop / row),
    focus: () => box.current!.focus({ preventScroll: true }),
  }), [row]);

  const from = Math.min(view.from, held?.from ?? Infinity);
  const to = Math.min(lines.length, Math.max(view.to, (held?.to ?? 0) + 1));
  const drawn: ReactNode[] = [];
  let next = found.findIndex(({ line }) => line >= from);
  for (let line = from; line < to; line += 1) {
    const marks: Found[] = [];
    for (; next >= 0 && next < found.length && found[next].line === line; next += 1) marks.push(found[next]);
    drawn.push(
      <div key={line} data-line={line} data-prompt={prompts.has(line) || undefined} className={css.row}>{withMarks(lines[line], marks, now)}{'\n'}</div>,
    );
  }
  return (
    <div ref={box} className={css.lines} role="log" aria-label={label} aria-live="off" tabIndex={0} onScroll={look} data-sideways>
      <span data-measure className={css.measure} aria-hidden="true">MMMMMMMMMM</span>
      <div className={css.sheet} style={{ height: lines.length * row }}>
        <div style={{ transform: `translateY(${from * row}px)` }}>{drawn}</div>
      </div>
    </div>
  );
}

function withMarks(text: string, marks: Found[], now: Found | null): ReactNode {
  if (!marks.length) return text;
  const parts: ReactNode[] = [];
  let at = 0;
  for (const mark of marks) {
    parts.push(text.slice(at, mark.from), <mark key={mark.from} data-now={mark === now || undefined}>{text.slice(mark.from, mark.to)}</mark>);
    at = mark.to;
  }
  return [...parts, text.slice(at)];
}
