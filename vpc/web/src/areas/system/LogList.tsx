import { useLayoutEffect, useRef, useState } from 'react';
import { Button, formatTime, Sheet, usePc, VirtualList } from '../../core/index.ts';
import css from './system.module.css';

/** One line of output as it is shown: of the journal or of a container. `earlier` is the button above the oldest one. */
export type Shown = { time: number | null; tag?: string; text: string; bad?: boolean } | { skipped: number } | { earlier: () => void; busy: boolean };

const clock = (time: number | null) => (time ? formatTime(time) : '');

/** Lines in a box of their own, two rows each at most; a tap shows a line whole. */
export function LogList({ lines, follow, label }: { lines: Shown[]; follow: boolean; label: string }) {
  const pc = usePc();
  const [open, setOpen] = useState<Shown | null>(null);
  // The list keeps to the end only when it stood there at its first look, so it is put there before that look.
  const box = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const list = box.current?.querySelector('[role="list"]');
    if (follow && list) list.scrollTop = list.scrollHeight;
  }, []);
  return (
    <div ref={box} className={css.passing}>
      <VirtualList label={label} rowHeight={48} items={lines} follow={follow} keyOf={(_, i) => i} render={(line) => {
        if ('skipped' in line) return <p className={css.skipped}>{line.skipped} lines skipped</p>;
        if ('earlier' in line) return <div className={css.skipped}><Button busy={line.busy} onClick={line.earlier}>Load earlier</Button></div>;
        return (
          <button type="button" className={css.log} data-bad={line.bad || undefined} onClick={() => setOpen(line)}>
            <span data-cut>
              <span className={css.meta}>{[clock(line.time), line.tag].filter(Boolean).join(' ')}</span> {line.text}
            </span>
          </button>
        );
      }} />
      {open && 'text' in open && (
        <Sheet open onClose={() => setOpen(null)} title={[open.tag, clock(open.time)].filter(Boolean).join(', ') || 'Line'} pc={pc.name} wide>
          <p className={css.command}>{open.text}</p>
        </Sheet>
      )}
    </div>
  );
}
