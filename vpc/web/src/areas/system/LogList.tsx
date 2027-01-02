import { useLayoutEffect, useRef, useState, type UIEvent } from 'react';
import { Button, formatWhen, Sheet, usePc, VirtualList } from '../../core/index.ts';
import { FileName } from '../../core/kit/FileName.tsx';
import logs from './logs.module.css';
import css from './system.module.css';

/** One line of output as it is shown: of the journal or of a container. `earlier` is the button above the oldest one. */
export type Shown = { time: number | null; tag?: string; text: string; bad?: boolean } | { skipped: number } | { earlier: () => void; busy: boolean };

/** To the second, because many lines come within one minute; the day before it for an older line. */
const clock = (time: number | null) => (time ? `${formatWhen(time)}:${String(Math.floor(time) % 60).padStart(2, '0')}` : '');

type Props = {
  lines: Shown[]; follow: boolean; label: string;
  /** The number of the first line and the round it counts in (useLines.ts): lines that come or go above him do not move what he reads. */
  first: number; round: number;
};

/** Lines in a box of their own, two rows each at most; a tap shows a line whole. */
export function LogList({ lines, follow, label, first, round }: Props) {
  const pc = usePc();
  const [open, setOpen] = useState<Shown | null>(null);
  const [, redraw] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const looked = useRef(false);
  const place = useRef({ top: 0, below: 0 });
  const next = first + lines.length;                              // the number of the line that will come
  const before = useRef({ first, round, next });
  const list = () => box.current?.querySelector<HTMLElement>('[role="list"]');

  // Before the browser has cut the place off, because the list became shorter.
  const note = ({ target }: UIEvent) => {
    const { scrollTop, clientHeight, scrollHeight } = target as HTMLElement;
    place.current = { top: scrollTop, below: scrollHeight - scrollTop - clientHeight };
  };
  useLayoutEffect(() => {
    const gone = before.current.round === round ? first - before.current.first : 0;
    const more = before.current.next !== next;
    before.current = { first, round, next };
    const now = list();
    const row = now?.querySelector<HTMLElement>('[role="listitem"]');
    if (!now || !row) return;
    const height = parseFloat(row.style.height);
    const atEnd = follow && place.current.below <= height;
    if (!gone && !(atEnd && more)) return;
    now.scrollTop = atEnd ? now.scrollHeight : Math.max(0, place.current.top - gone * height);
    // The browser tells the list of its new place a frame later, and it would stand empty until then. A change of state made here
    // is drawn before the picture, and takes what the list has just learned along.
    now.dispatchEvent(new Event('scroll'));
    redraw((n) => n + 1);
  }, [first, round, follow, next]);

  // The newest lines first, also those of a boot that has ended. The list keeps to the end only when it stood there at its first
  // look, so it is put there before that look, and there again when he follows again.
  useLayoutEffect(() => {
    const now = list();
    if (now && (follow || !looked.current)) now.scrollTop = now.scrollHeight;
    looked.current = true;
  }, [follow]);
  return (
    <div ref={box} className={`${css.passing} ${logs.box}`} onScrollCapture={note}>
      <VirtualList label={label} rowHeight={48} items={lines} follow={follow} keyOf={(_, i) => first + i} render={(line) => {
        if ('skipped' in line) return <p className={logs.skipped}>{line.skipped} {line.skipped === 1 ? 'line' : 'lines'} skipped</p>;
        if ('earlier' in line) return <div className={logs.skipped}><Button busy={line.busy} onClick={line.earlier}>Load earlier</Button></div>;
        return (
          <button type="button" className={logs.log} data-bad={line.bad || undefined} onClick={() => setOpen(line)}>
            <span data-cut>
              <span className={logs.meta}>{line.time ? `${clock(line.time)} ` : ''}{line.tag && <span className={logs.tag} data-cut><FileName name={line.tag} /></span>}</span> {line.text}
            </span>
          </button>
        );
      }} />
      {open && 'text' in open && (
        // A title of two rows breaks before or after the date, not inside it: the spaces before its comma hold.
        <Sheet open onClose={() => setOpen(null)} title={open.time ? `Line of ${clock(open.time).replace(/ (?=.*,)/g, '\u00a0')}` : 'Line'} pc={pc.name} wide>
          {open.tag && <p className={css.why}>{open.tag}</p>}
          <p className={css.command}>{open.text}</p>
        </Sheet>
      )}
    </div>
  );
}
