import { IconX } from '@tabler/icons-react';
import { useContext, useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { PcContext, usePcs } from '../state/hooks.ts';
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
  /** It acts as root, or on something that the PC protects: the name of the PC stands in the colour of danger. */
  danger?: boolean;
  /** 70 % of a computer's window, for forms and long lists. */
  wide?: boolean;
  /** A question about a PC: its picture stands beside it, and Cancel takes the place of the cross. */
  asks?: boolean;
};

const EXIT_MS = 180;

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
  const heading = useId();
  const pcs = usePcs();
  const owner = pcs.find(({ name }) => name === pc);
  const around = useContext(PcContext);
  const scope = owner ?? pcs.find(({ name }) => name === around);     // its hooks ask that PC, also when it does not name it
  useBackButton(open ? onClose : null);
  useEffect(() => {
    const element = dialog.current!;
    if (!element.open) element.showModal();
    (element.querySelector<HTMLElement>('[data-autofocus]') ?? element).focus();
    return () => element.close();
  }, []);
  const body = (
    <>
      <header className={css.head}>
        {owner && <PcBadge pc={owner} size={32} />}
        <div className={css.heads}>
          <h2 id={heading} data-cut={asks ? undefined : true}>{title}</h2>
          {owner && (danger || !title.includes(owner.name)) && !asks && <p className={css.owner} data-danger={danger || undefined}>{owner.name}</p>}
        </div>
        {asks && owner ? <PcPicture pc={owner} small /> : <Button kind="plain" icon={IconX} label="Close" onClick={onClose} />}
      </header>
      <div className={css.body}>{children}</div>
      {actions && <footer className={css.actions}>{actions}</footer>}
    </>
  );
  // In the body, so that no style of the place where it was opened reaches it.
  return createPortal(
    <dialog ref={dialog} className={css.dialog} aria-labelledby={heading} tabIndex={-1} data-closing={!open || undefined} data-wide={wide || undefined}
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      onPointerDown={(event) => { if (event.target === dialog.current) onClose(); }}>
      {scope ? <PcScope pc={scope} className={css.panel}>{body}</PcScope> : <div className={css.panel}>{body}</div>}
    </dialog>,
    document.body,
  );
}
