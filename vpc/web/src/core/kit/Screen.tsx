import { IconChevronLeft } from '@tabler/icons-react';
import { useLayoutEffect, useRef, type ReactNode } from 'react';
import { useLink, usePc } from '../state/hooks.ts';
import { back, usePath } from '../state/nav.ts';
import { useSize } from '../state/size.ts';
import { inTelegram } from '../telegram/telegram.ts';
import { UnlockButton } from '../shell/UnlockButton.tsx';
import { Button } from './Button.tsx';
import { PcBadge } from './PcBadge.tsx';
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
  // Telegram has a Back button of its own; beside the list of the settings there is nothing to go back to.
  const wayBack = path.length > 2 && !inTelegram && (size === 'phone' || path.length > 3 || path[1] !== 'settings');
  const goBack = wayBack && <Button kind="plain" icon={IconChevronLeft} label="Back" onClick={back} />;
  return (
    <div className={css.screen} data-fill={fill || undefined} data-wide={wide || undefined}>
      {(title || actions) && (size === 'phone' && title ? <Line title={title} goBack={goBack}>{actions}</Line> : (
        <div className={css.title}>{goBack}<h1>{title}</h1>{actions}</div>
      ))}
      {top && <div className={css.top}>{top}</div>}
      {fill ? <div className={css.filled} data-filled>{children}</div> : (
        <div ref={box} className={css.scroll} onScroll={(event) => places.set(place, event.currentTarget.scrollTop)}>
          <div className={css.content}>{children}</div>
        </div>
      )}
      {bottom && <div className={css.bottom} data-foot>{bottom}</div>}
    </div>
  );
}

/** Takes the place of the PC's own line (shell/PcHeader.tsx) while this page is on view. */
function Line({ title, goBack, children }: { title: string; goBack: ReactNode; children: ReactNode }) {
  const pc = usePc();
  const link = useLink();
  return (
    <header className={css.line} data-titled>
      {goBack}
      <PcBadge pc={pc} size={24} />
      <div className={css.names}><h1 data-cut>{title}</h1><p>{pc.name}</p></div>
      {link && <UnlockButton link={link} />}
      {children}
    </header>
  );
}
