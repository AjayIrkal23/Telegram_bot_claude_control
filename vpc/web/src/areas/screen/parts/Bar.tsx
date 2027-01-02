import { IconChevronDown, IconChevronLeft, IconMaximize, IconMinimize, IconZoomIn, IconZoomOut } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { Button, PcBadge, usePc } from '../../../core/index.ts';
import type { InputState, Stage } from '../stage.ts';
import type { ViewerState } from '../types/view.ts';
import { DIRECT, RELAY, RELAY_LONG } from '../words.ts';
import css from './bars.module.css';

export type BarProps = {
  stage: Stage | null; view: ViewerState; input: InputState; monitor: string;
  /** Absent with one monitor. */
  onMonitors?: () => void;
  /** The bars of the app are covered: this one says which PC it is and leads back. */
  onBack?: () => void;
  onPath: () => void;
  full: boolean; onFull: () => void;
  /** On a phone's side: the tools stand in this row too. */
  children?: ReactNode;
};

/** The line above the picture: which monitor, which way it comes, and how large. */
export function Bar({ stage, view, input, monitor, onMonitors, onBack, onPath, full, onFull, children }: BarProps) {
  const pc = usePc();
  return (
    <div className={css.bar}>
      {onBack && <Button kind="plain" icon={IconChevronLeft} label="Back" onClick={onBack} />}
      {onBack && <span className={css.owner}><PcBadge pc={pc} size={24} /><b data-cut>{pc.name}</b></span>}
      {onMonitors
        ? <button type="button" className={css.monitor} onClick={onMonitors} aria-label={`${monitor}. Choose another monitor`}><span data-cut>{monitor}</span><IconChevronDown size={18} aria-hidden="true" /></button>
        : <span className={css.monitor}><span data-cut>{monitor}</span></span>}
      <span className={css.room}>
        {view.phase === 'live' && (
          <button type="button" className={css.path} data-direct={view.direct || undefined} title={view.direct ? DIRECT : RELAY_LONG} onClick={onPath}>
            {view.direct ? <span data-cut>{DIRECT}</span> : <><span data-cut className={css.long}>{RELAY}</span><span data-cut className={css.short}>Relay</span></>}
          </button>
        )}
      </span>
      {children}
      <Button kind="plain" icon={input.zoomed ? IconZoomOut : IconZoomIn} label={input.zoomed ? 'Whole picture' : 'Larger'} onClick={() => stage?.surface.toggleZoom()} />
      <Button kind="plain" icon={full ? IconMinimize : IconMaximize} label={full ? 'Leave full screen' : 'Full screen'} onClick={onFull} />
    </div>
  );
}