import { IconChevronLeft, IconCode, IconDots, IconHistory, IconTerminal2 } from '@tabler/icons-react';
import { Badge, Button, PcBadge, usePc, useSystem } from '../../../core/index.ts';
import type { LineState } from '../types/term.ts';
import css from './parts.module.css';

export type BarProps = {
  line: LineState; title: string; root: boolean; touch: boolean;
  /** The header of the PC is not on view: the bar says whose terminal this is. */
  marked: boolean;
  onBack?: () => void; onHistory: () => void; onCommands: () => void; onCode?: () => void; onMore: () => void;
};

/** Which terminal this is, what runs in it, and the few things that he needs all the time. */
export function Bar({ line, title, root, touch, marked, onBack, onHistory, onCommands, onCode, onMore }: BarProps) {
  const pc = usePc();
  const words = useSystem();
  const { state } = line;
  const runs = [state?.command, state?.folder && words.path.name(state.folder)].filter(Boolean).join(' · ');
  return (
    <div className={css.bar} data-root={root || undefined}>
      {onBack && <Button kind="plain" icon={IconChevronLeft} label="Back to the list" onClick={onBack} />}
      {marked && <PcBadge pc={pc} size={24} />}
      <div className={css.names}>
        <p className={css.title}><span data-cut title={title}>{title}</span>{root && <Badge tone="danger">{words.root}</Badge>}</p>
        <p className={css.runs} data-cut title={state?.folder}>{marked ? `${pc.name} · ` : ''}{runs || ' '}</p>
      </div>
      {!touch && <Button kind="plain" icon={IconTerminal2} label="Commands" onClick={onCommands} />}
      {onCode && <Button kind="plain" icon={IconCode} label="Code" onClick={onCode} />}
      <Button kind="plain" icon={IconHistory} label="History" onClick={onHistory} />
      <Button kind="plain" icon={IconDots} label="More" onClick={onMore} />
    </div>
  );
}
