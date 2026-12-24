import { IconAlertTriangle } from '@tabler/icons-react';
import { Fragment, useEffect, useRef } from 'react';
import { PcBadge } from '../kit/PcBadge.tsx';
import { usePcs } from '../state/hooks.ts';
import { overlays, toasts } from '../state/overlays.ts';
import css from './banners.module.css';

export function Overlays() {
  return <>{overlays.use().map(({ id, element }) => <Fragment key={id}>{element}</Fragment>)}</>;
}

/** In the browser's top layer, so that a line stands above an open sheet too. */
export function Toasts() {
  const list = toasts.use();
  const pcs = usePcs();
  const box = useRef<HTMLDivElement>(null);
  const newest = list.at(-1)?.id;
  useEffect(() => {
    const element = box.current;
    if (!element?.showPopover) return;
    if (element.matches(':popover-open')) element.hidePopover();
    if (newest !== undefined) element.showPopover();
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
