import type { ReactNode } from 'react';
import { useLinkState } from '../../core/index.ts';
import { Silent } from '../overview/Silent.tsx';
import css from './system.module.css';

/**
 * What changes something. While the PC does not answer all of it is grey, for this one reason. A sheet says it above its buttons; a
 * page (`onPage`) has said it at its top. `className` for what does not stand in a row like the buttons of most sheets.
 */
export function Keys({ onPage, className = css.buttons, children }: { onPage?: boolean; className?: string; children: ReactNode }) {
  const { state } = useLinkState();
  return (
    <>
      {!onPage && <Silent />}
      <fieldset className={`${css.keys} ${className}`} disabled={state === 'offline'}>{children}</fieldset>
    </>
  );
}
