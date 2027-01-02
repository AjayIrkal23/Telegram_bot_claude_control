import { IconPointer } from '@tabler/icons-react';
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from 'react';
import { go, isPhone, PcBadge, Sheet, usePc, useSize } from '../../core/index.ts';
import { useFull } from './hooks/useFull.ts';
import { useShape } from './hooks/useShape.ts';
import { useStage } from './hooks/useStage.ts';
import { useKept } from './kept.ts';
import css from './live.module.css';
import { Bar } from './parts/Bar.tsx';
import { ClipSheet } from './parts/ClipSheet.tsx';
import { Combos, Controls } from './parts/Controls.tsx';
import { FingerSheet } from './parts/FingerSheet.tsx';
import { KeyBar } from './parts/KeyBar.tsx';
import { MonitorMap } from './parts/MonitorMap.tsx';
import { MouseButtons } from './parts/MouseButtons.tsx';
import { Banner, Cover } from './parts/Notices.tsx';
import { Tools, type SheetName } from './parts/Tools.tsx';
import own from './picture.module.css';
import { Edge } from './split/Edge.tsx';
import { MOST, PANEL } from './split/split.ts';
import { usePanel } from './split/usePanel.ts';
import { useSplit } from './split/useSplit.ts';
import type { Monitor } from './types/wire.ts';

const percent = (part: number) => Math.round(part * 100);

/** One monitor, live, with everything around it. The picture itself and all input belong to `Stage`; this draws what changes seldom. */
export function Live({ rows, monitor, onMonitor }: { rows: Monitor[]; monitor: Monitor; onMonitor: (id: string) => void }) {
  const pc = usePc();
  const size = useSize();
  const [kept, keep] = useKept(pc.name);
  const [sheet, setSheet] = useState<SheetName | 'copy' | null>(null);
  const [pasted, setPasted] = useState<string | null>(null);
  const parts = {
    box: useRef<HTMLDivElement>(null), canvas: useRef<HTMLCanvasElement>(null), mark: useRef<HTMLSpanElement>(null), field: useRef<HTMLTextAreaElement>(null),
    map: useRef<HTMLDivElement>(null), small: useRef<HTMLCanvasElement>(null), part: useRef<HTMLSpanElement>(null),
  };
  const { stage, view, input } = useStage(monitor, parts, kept, (text) => { setPasted(text); setSheet('clipboard'); });

  const keyboard = isPhone && input.types;
  const { sideways, low } = useShape(keyboard, () => stage?.blur());
  const [full, setFull] = useFull();
  const side = size === 'wide' && !isPhone;                          // a computer with room for the panel
  const covers = full || (isPhone && (keyboard || low));
  const area = isPhone && kept.mode === 'trackpad';
  const moved = (phase: 'start' | 'end' | null) => { if (phase) stage?.edge(phase === 'start'); else stage?.surface.measure(); };
  const split = useSplit({ sideways, keyboard, monitor, picture: parts.box, kept, keep, moved });
  const panel = usePanel(kept, keep, moved);
  const bindArea = useCallback((element: HTMLDivElement | null) => (element && stage ? stage.bindArea(element) : undefined), [stage]);
  useEffect(() => { stage?.surface.measure(); }, [stage, covers, sheet]);
  const axis = !area || kept.whole ? null : sideways ? 'x' : 'y';
  useLayoutEffect(() => { stage?.surface.closer(axis); }, [stage, axis]);

  const many = rows.length > 1;
  const close = () => { setSheet(null); setPasted(null); };
  const choose = (id: string) => { close(); onMonitor(id); };
  const map = many ? <MonitorMap rows={rows} chosen={monitor.id} onChoose={choose} /> : undefined;
  const lock = () => { if (stage && !stage.hands.looks) stage.hands.clicks.lock(!input.dragLock); };
  const takes = view.phase === 'live' && !view.control;                  // the PC takes his input
  const tools = <Tools small={low} onSheet={setSheet} onKeyboard={() => stage?.focus()} drags={input.dragLock} onDrag={lock} held={!takes} />;
  const bare = full && !isPhone;                                     // a computer's whole display: only the picture and a chip
  const ask = !isPhone && takes && !input.types;
  const badge = <p className={css.badge} data-on={input.types || undefined}>{input.types ? `Keyboard goes to ${pc.name}` : 'Keyboard stays here'}</p>;

  return (
    <div className={css.live} data-covers={covers || undefined} data-low={low || undefined}>
      {!side && !bare && !keyboard && (
        <Bar stage={stage} view={view} input={input} monitor={monitor.name} onMonitors={many ? () => setSheet('monitors') : undefined}
          onBack={covers ? () => (full ? setFull(false) : go([pc.name, 'overview'])) : undefined} onPath={() => setSheet('more')}
          full={full} onFull={() => setFull(!full)}>
          {low && tools}
        </Bar>
      )}
      <div className={css.middle}>
        <div className={css.column}>
          <Banner stage={stage} view={view} />
          <div ref={split.box} className={css.split} data-sideways-split={sideways || undefined} data-area={area || undefined} style={{ '--part': split.part } as CSSProperties}>
            <div className={own.picture} data-keys="pc">
              <div ref={parts.box} className={own.box} data-cut data-pic data-old={view.phase !== 'live' || undefined} data-bare={bare || undefined}>
                <canvas ref={parts.canvas} width={0} height={0} aria-label={`${monitor.name} of ${pc.name}, live`} role="img" />
                <span ref={parts.mark} className={own.mark} data-kind="ring" hidden aria-hidden="true" />
              </div>
              <div ref={parts.map} className={own.map} data-shown="false" role="img" aria-label="The whole monitor and the part on view">
                <canvas ref={parts.small} width={0} height={0} />
                <span ref={parts.part} />
              </div>
              <textarea ref={parts.field} className={own.field} aria-label={`Keyboard of ${pc.name}`} tabIndex={-1} autoCapitalize="off" autoComplete="off"
                autoCorrect="off" spellCheck={false} />
              {ask && !sheet && <button type="button" className={own.ask} onClick={() => stage?.focus()}><span>Click to control {pc.name}</span></button>}
              <Cover stage={stage} view={view} onOther={many ? () => onMonitor(rows.find(({ id }) => id !== monitor.id)!.id) : undefined} />
            </div>
            {area && (
              <>
                <div className={css.areaBox} onPointerDown={(event) => event.preventDefault()}>
                  <div ref={bindArea} className={css.area} aria-label="Mouse area" role="group"><IconPointer size={28} stroke={1.4} aria-hidden="true" /></div>
                  <MouseButtons stage={stage} held={!takes} />
                </div>
                <Edge handlers={split.handlers} label="Size of the mouse area" value={percent(split.part)} least={0} most={percent(MOST)} sideways={sideways} />
              </>
            )}
          </div>
        </div>
        {side && !bare && (
          <aside ref={panel.box} className={css.panel} style={{ '--panel': `${panel.wide}px` } as CSSProperties} aria-label="Controls">
            <Edge slim sideways handlers={panel.handlers} label="Width of the controls" value={panel.wide} least={PANEL.least} most={PANEL.most} />
            <div className={css.scroll}>
              {badge}
              <Controls stage={stage} view={view} input={input} kept={kept} keep={keep} monitors={map} onPaste={() => setSheet('clipboard')}
                onCopy={() => { stage?.viewer.copy(); setSheet('copy'); }} full={full} onFull={() => setFull(true)} />
            </div>
          </aside>
        )}
      </div>
      {bare && (
        // The keyboard stays until the sheet takes it: the words would shrink away from under the pointer, and the click with them.
        <button type="button" className={css.chip} onPointerDown={(event) => event.preventDefault()} onClick={() => setSheet('more')} title="Controls">
          <PcBadge pc={pc} size={20} />{input.types ? `Keyboard goes to ${pc.name}` : pc.name}
        </button>
      )}
      {!side && !bare && !isPhone && badge}
      {keyboard ? <KeyBar stage={stage} input={input} /> : !side && !bare && !low && tools}

      <Sheet open={sheet === 'monitors'} onClose={close} title="Monitors" pc={pc.name}>{map}</Sheet>
      <Sheet open={sheet === 'more'} onClose={close} title="Screen" pc={pc.name}>
        <Controls stage={stage} view={view} input={input} kept={kept} keep={keep} onKey={close} onFingers={() => setSheet('fingers')} monitors={bare ? map : undefined}
          onPaste={bare ? () => setSheet('clipboard') : undefined} onCopy={() => { stage?.viewer.copy(); setSheet('copy'); }}
          full={full} onFull={bare ? () => { close(); setFull(false); } : undefined} />
      </Sheet>
      <Sheet open={sheet === 'keys'} onClose={close} title="Keys" pc={pc.name}><Combos stage={stage} typing={takes} onKey={close} /></Sheet>
      <FingerSheet open={sheet === 'fingers'} onClose={close} mode={kept.mode} onMode={(mode) => keep({ mode })} />
      <ClipSheet open={sheet === 'clipboard' || sheet === 'copy'} copies={sheet === 'copy'} onClose={close} stage={stage} view={view} pasted={pasted} />
    </div>
  );
}
