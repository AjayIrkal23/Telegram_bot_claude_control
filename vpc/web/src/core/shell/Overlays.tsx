import { IconAlertTriangle } from '@tabler/icons-react';
import { Fragment, useLayoutEffect, useRef } from 'react';
import { PcBadge } from '../kit/PcBadge.tsx';
import { topDialog } from '../kit/topDialog.ts';
import { usePcs } from '../state/hooks.ts';
import { overlays, toasts } from '../state/overlays.ts';
import css from './banners.module.css';

export function Overlays() {
  return <>{overlays.use().map(({ id, element }) => <Fragment key={id}>{element}</Fragment>)}</>;
}

/**
 * What a page keeps at its foot and a short message may not cover: rows of keys and tools (`role="toolbar"`), bars that a page marks (`data-foot`,
 * also the one of kit/Screen.tsx); and, found by their place because those areas mark nothing of their own: the line of a terminal and the chip
 * "Click to control" of the live screen.
 */
const FEET = ['[role="toolbar"]', '[data-foot]', '[data-keys="pc"] + div', '[data-keys="pc"] > button > span'].join();

/** Where the sheet on top begins, 0 without one: the message stands just above it, clear of its keys and of those at the head of the page. */
const sheetTop = (): number => topDialog()?.firstElementChild?.getBoundingClientRect().top ?? 0;

/** From the end of the window up to the highest of the bars in its lower half. */
function covered(): number {
  const tops = [...document.querySelectorAll(FEET)].map((bar) => bar.getBoundingClientRect())
    .filter(({ top, height }) => height > 0 && top > window.innerHeight / 2).map(({ top }) => top);
  return tops.length ? window.innerHeight - Math.min(...tops) : 0;
}

/** In the browser's top layer, so that a line stands above an open sheet too. */
export function Toasts() {
  const list = toasts.use();
  const pcs = usePcs();
  const box = useRef<HTMLDivElement>(null);
  const newest = list.at(-1)?.id;
  useLayoutEffect(() => {
    const element = box.current!;
    const root = document.documentElement.style;
    let below: Element | null = null;
    // What was shown last lies on top: shown anew, the line stands over a sheet that came after it and does not shine through its glass.
    const raise = () => {
      below = topDialog();
      if (!element.showPopover) return;
      if (element.matches(':popover-open')) element.hidePopover();
      if (newest !== undefined) element.showPopover();
    };
    raise();
    // A sheet that reaches to the top gets lower by this much while the line stands there (kit/sheet.module.css).
    if (newest === undefined) {
      root.removeProperty('--said');
      return undefined;
    }
    root.setProperty('--said', `${element.offsetHeight + 8}px`);
    const clear = () => {
      if (topDialog() !== below) raise();
      element.style.setProperty('--clear', `${covered()}px`);
      element.style.setProperty('--sheet-top', `${sheetTop()}px`);
    };
    clear();
    // A page may draw its bars only after the line came, he may move to another one, a sheet may open and then rise into its place.
    let frame = 0;
    const again = () => { frame ||= requestAnimationFrame(() => { frame = 0; clear(); }); };
    const watcher = new MutationObserver(again);
    watcher.observe(document.body, { childList: true, subtree: true, attributeFilter: ['open'] });
    document.addEventListener('animationend', again, true);
    window.addEventListener('resize', again);
    // An iPhone's keyboard only makes the visual viewport lower: the sheet moves up, and none of the three above says so.
    const seen = window.visualViewport;
    seen?.addEventListener('resize', again);
    return () => {
      watcher.disconnect();
      document.removeEventListener('animationend', again, true);
      window.removeEventListener('resize', again);
      seen?.removeEventListener('resize', again);
      cancelAnimationFrame(frame);
    };
  }, [newest]);
  return (
    <div ref={box} popover="manual" className={css.toasts} role="status" aria-live="polite">
      {list.map(({ id, kind, text, pc }) => {
        const owner = pcs.find(({ name }) => name === pc);
        return (
          <p key={id} className={css.toast}>
            {kind === 'warn' ? <IconAlertTriangle size={20} stroke={2} aria-hidden="true" /> : owner && <PcBadge pc={owner} size={20} />}
            {text}
          </p>
        );
      })}
    </div>
  );
}
