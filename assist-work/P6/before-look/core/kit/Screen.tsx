import { IconChevronLeft } from '@tabler/icons-react';
import { useLayoutEffect, useRef, type ReactNode } from 'react';
import { back, usePath } from '../state/nav.ts';
import { useSize } from '../state/size.ts';
import { inTelegram } from '../telegram/telegram.ts';
import { Button } from './Button.tsx';
import css from './screen.module.css';

export type ScreenProps = {
  children: ReactNode;
  /** The name of the page. The four tabs need none: their tab says it. */
  title?: string;
  /** Buttons at the right end of the title. */
  actions?: ReactNode;
  /** Stays above the scrolling part: search and filters. */
  top?: ReactNode;
  /** Stays at the bottom: the actions for what is selected. */
  bottom?: ReactNode;
  /** The full width of a computer's window, for tables and tiles. Without it lines stay short enough to read. */
  wide?: boolean;
  /** No padding and no scrolling: the page fills the box itself (terminal, screen). */
  fill?: boolean;
};

const places = new Map<string, number>();

/** The frame of a page inside a PC. Coming back to it, he finds it where he left it. */
export function Screen({ children, title, actions, top, bottom, wide, fill }: ScreenProps) {
  const path = usePath();
  const size = useSize();
  const box = useRef<HTMLDivElement>(null);
  const place = path.join('/');
  useLayoutEffect(() => {
    if (box.current) box.current.scrollTop = places.get(place) ?? 0;
  }, [place]);
  // Telegram has a Back button of its own; beside the list of a wide window there is nothing to go back to.
  const wayBack = path.length > 2 && !inTelegram && (size !== 'wide' || path.length > 3 || path[1] !== 'settings');
  return (
    <div className={css.screen} data-fill={fill || undefined} data-wide={wide || undefined}>
      {(title || actions) && (
        <div className={css.title}>
          {wayBack && <Button kind="plain" icon={IconChevronLeft} label="Back" onClick={back} />}
          <h1>{title}</h1>
          {actions}
        </div>
      )}
      {top && <div className={css.top}>{top}</div>}
      {fill ? <div className={css.filled}>{children}</div> : (
        <div ref={box} className={css.scroll} onScroll={(event) => places.set(place, event.currentTarget.scrollTop)}>
          <div className={css.content}>{children}</div>
        </div>
      )}
      {bottom && <div className={css.bottom}>{bottom}</div>}
    </div>
  );
}
