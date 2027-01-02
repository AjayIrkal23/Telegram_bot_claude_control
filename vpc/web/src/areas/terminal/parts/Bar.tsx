import { IconChevronLeft, IconCode, IconDots, IconHistory, IconTerminal2 } from '@tabler/icons-react';
import { Button, PcBadge, usePc, useSystem } from '../../../core/index.ts';
import { FileName } from '../../../core/kit/FileName.tsx';
import type { LineState } from '../types/term.ts';
import css from './parts.module.css';

export type BarProps = {
  line: LineState; title: string; root: boolean;
  /** The header of the PC is not on view: the bar says whose terminal this is. */
  marked: boolean;
  /** A field below has the cursor and the phone's keyboard is open. */
  typing?: boolean;
  onBack?: () => void; onHistory: () => void; onCommands?: () => void; onCode?: () => void; onMore: () => void;
};

/** Which terminal this is, what runs in it, and the few things that he needs all the time. */
export function Bar({ line, title, root, marked, typing, onBack, onHistory, onCommands, onCode, onMore }: BarProps) {
  const pc = usePc();
  const words = useSystem();
  const { state } = line;
  const runs = [state?.command, state?.folder && words.path.name(state.folder)].filter(Boolean).join(' · ');
  return (
    // A button that took the cursor would close the keyboard, the pane would move down with the app's bars, and the tap would hit nothing.
    // In capture: the bar is no control of its own.
    <div className={css.bar} onMouseDownCapture={(event) => { if (typing && (event.target as Element).closest('button')) event.preventDefault(); }}>
      {onBack && <Button kind="plain" icon={IconChevronLeft} label="Back" onClick={onBack} />}
      {marked && <PcBadge pc={pc} size={24} />}
      <div className={css.names}>
        <p className={css.title} data-cut title={title}><FileName name={title} /></p>
        <p className={css.runs} data-cut title={state?.folder}>
          {root && <span className={css.whose}><span>{words.root}</span> on {pc.name}</span>}
          {!root && marked ? pc.name : ''}{runs && (root || marked) ? ' · ' : ''}<span>{runs || ' '}</span>
        </p>
      </div>
      {onCommands && <Button kind="plain" icon={IconTerminal2} label="Commands" onClick={onCommands} />}
      {onCode && <Button kind="plain" icon={IconCode} label="Code" onClick={onCode} />}
      <Button kind="plain" icon={IconHistory} label="History" onClick={onHistory} />
      <Button kind="plain" icon={IconDots} label="More" onClick={onMore} />
    </div>
  );
}
