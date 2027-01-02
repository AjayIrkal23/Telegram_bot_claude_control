import { IconX } from '@tabler/icons-react';
import { Fragment, useContext, useEffect, useId, useLayoutEffect, useRef, useState, type MouseEvent, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { PcContext, usePcs } from '../state/hooks.ts';
import { usePicture } from '../state/picture.ts';
import { useBackButton } from '../telegram/buttons.ts';
import { Button } from './Button.tsx';
import { PcBadge, PcScope } from './PcBadge.tsx';
import { PcPicture } from './PcPicture.tsx';
import css from './sheet.module.css';

export type SheetProps = {
  open: boolean; onClose: () => void; title: string; children?: ReactNode;
  /** The PC it acts on: its sign stands before the title, and its name below it when the title does not say it. */
  pc?: string;
  /** Buttons that stay at the bottom while the rest scrolls. */
  actions?: ReactNode;
  /** It acts as root, or takes something away for good: the name of the PC stands below the title in any case. */
  danger?: boolean;
  /** 70 % of a computer's window, for forms and long lists. */
  wide?: boolean;
  /** A question about a PC: its picture stands beside it, and Cancel takes the place of the cross. */
  asks?: boolean;
};

const EXIT_MS = 180;
const TWICE_MS = 400;
const NEAR_PX = 24;

/** Where he pressed last. 0, 0 is no place: a key, or a program. */
const pressed = { x: 0, y: 0 };
window.addEventListener('pointerdown', ({ clientX, clientY }) => { pressed.x = clientX; pressed.y = clientY; }, true);

/** A word that is longer than a line breaks after "-", "_" or "." and not inside a part of it. Shorter ones stay whole. */
const parted = (title: string) => title.split(/(\S{25,})/)
  .flatMap((part, i) => (i % 2 ? part.match(/[^-_.]+[-_.]*|[-_.]+/g)! : part))
  .map((part, i) => <Fragment key={i}>{i > 0 && <wbr />}{part}</Fragment>);

/** Rises from the bottom on a phone and stands in the middle on a computer. Closes on Escape, Back and a tap beside it. */
export function Sheet(props: SheetProps) {
  const { open } = props;
  const [shown, setShown] = useState(open);
  if (open && !shown) setShown(true);
  useEffect(() => {
    if (open || !shown) return undefined;
    const timer = window.setTimeout(() => setShown(false), EXIT_MS);
    return () => clearTimeout(timer);
  }, [open, shown]);
  return shown ? <Open {...props} /> : null;
}

function Open({ open, onClose, title, children, pc, actions, danger, wide, asks }: SheetProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const beside = useRef(false);
  const opener = useRef<typeof pressed | null>({ ...pressed });
  const heading = useId();
  const pcs = usePcs();
  const owner = pcs.find(({ name }) => name === pc);
  const around = useContext(PcContext);
  const scope = owner ?? pcs.find(({ name }) => name === around);     // its hooks ask that PC, also when it does not name it
  const seen = usePicture(owner?.name ?? '');
  useBackButton(open ? onClose : null);
  // A layout effect: it closes the dialog while that still stands in the page, and only then does the browser give the focus back.
  useLayoutEffect(() => {
    const element = dialog.current!;
    if (!element.open) element.showModal();
    (element.querySelector<HTMLElement>('[data-autofocus]') ?? element).focus();
    return () => element.close();
  }, []);
  // The second tap of a double tap lands on what has just come up under the finger: it pressed a key of the PC, or closed the sheet again.
  useEffect(() => {
    const timer = window.setTimeout(() => { opener.current = null; }, TWICE_MS);
    return () => clearTimeout(timer);
  }, []);
  const second = (event: MouseEvent) => {
    const { x, y } = opener.current ?? { x: 0, y: 0 };
    const { clientX, clientY } = event;
    if (!(x || y) || !(clientX || clientY) || Math.hypot(clientX - x, clientY - y) > NEAR_PX) return;
    event.preventDefault();
    event.stopPropagation();
  };
  const body = (
    <>
      <header className={css.head}>
        {owner && <PcBadge pc={owner} size={32} />}
        <div className={css.heads}>
          <h2 id={heading} data-cut={asks ? undefined : true}>{parted(title)}</h2>
          {owner && (danger || !title.includes(owner.name)) && !asks && <p className={css.owner}>{owner.name}</p>}
        </div>
        {/* Without a picture it would draw the sign that stands before the title once more. */}
        {asks && owner ? seen && <PcPicture pc={owner} small /> : <Button kind="plain" icon={IconX} label="Close" onClick={onClose} />}
      </header>
      <div className={css.body}>{children}</div>
      {actions && <footer className={css.actions}>{actions}</footer>}
    </>
  );
  // In the body, so that no style of the place where it was opened reaches it.
  return createPortal(
    <dialog ref={dialog} className={css.dialog} aria-labelledby={heading} tabIndex={-1} data-closing={!open || undefined} data-wide={wide || undefined}
      onPointerDownCapture={second} onClickCapture={second} onCancel={(event) => { event.preventDefault(); onClose(); }}
      // It goes with the click, not when the finger comes down: the click would else meet what lies behind it.
      onPointerDown={(event) => { beside.current = event.target === dialog.current; }}
      onClick={(event) => { if (beside.current && event.target === dialog.current) onClose(); }}>
      {scope ? <PcScope pc={scope} className={css.panel}>{body}</PcScope> : <div className={css.panel}>{body}</div>}
    </dialog>,
    document.body,
  );
}
