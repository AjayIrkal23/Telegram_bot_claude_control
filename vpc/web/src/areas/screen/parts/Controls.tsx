import { IconArrowUpRight, IconMaximize, IconMinimize, IconZoomIn, IconZoomOut } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { Button, inTelegram, isPhone, Row, Section, Segmented, Toggle, useAct, usePc, useSession } from '../../../core/index.ts';
import { IS_MAC } from '../hooks/useStage.ts';
import { canListen } from '../sound/player.ts';
import type { InputState, Stage } from '../stage.ts';
import type { Kept, ViewerState } from '../types/view.ts';
import { DIRECT, RELAY_LONG, useKeyNames } from '../words.ts';
import { DataRow } from './DataRow.tsx';
import { NoInput, openInBrowser } from './Notices.tsx';
import css from './sheets.module.css';

export type ControlsProps = {
  stage: Stage | null; view: ViewerState; input: InputState; kept: Kept; keep: (patch: Partial<Kept>) => void;
  /** The map of the monitors, where there is room for it. */
  monitors?: ReactNode;
  /** Where no row of buttons is below the picture, keys and clipboard stand here too. */
  onPaste?: () => void; onCopy?: () => void;
  /** Something was sent: a sheet closes, so that he sees what it did. */
  onKey?: () => void;
  /** What the fingers of a phone do: the sheet of a phone has the row, the panel of a computer does not. */
  onFingers?: () => void;
  /** Where no bar above the picture has these buttons. */
  full: boolean; onFull?: () => void;
};

const canCatch = (): boolean => !isPhone && typeof Element.prototype.requestPointerLock === 'function';

const Group = ({ title, children }: { title: string; children: ReactNode }) => <section className={css.group}><h2>{title}</h2>{children}</section>;

/** Keys that a phone does not have, and that a computer keeps for itself. `onKey`: one was sent; a sheet closes, so that he sees what it did. */
export function Combos({ stage, typing, onKey }: { stage: Stage | null; typing: boolean; onKey?: () => void }) {
  const act = useAct();
  const { actions } = useSession();
  const { combos } = useKeyNames();
  return (
    <>
      {onKey && !typing && <NoInput />}
      {/* A press must not take the keyboard from the picture's field: he goes on typing after Alt+Tab. */}
      <div className={css.keys} onPointerDown={(event) => event.preventDefault()}>
        {combos.map(({ id, label, code, mods }) => <Button key={id} disabled={!typing} onClick={() => { stage?.hands.tap(code, mods); onKey?.(); }}>{label}</Button>)}
        {actions.has('power.lock') && <Button onClick={() => act('power.lock')}>Lock</Button>}
      </div>
      {!isPhone && <p className={css.note}>Ctrl+Alt+Shift takes the keyboard back.</p>}
    </>
  );
}

/** Everything around the picture that is not needed all the time: the panel of a computer, and "More" on a phone. */
export function Controls({ stage, view, input, kept, keep, monitors, onPaste, onCopy, onKey, onFingers, full, onFull }: ControlsProps) {
  const pc = usePc();
  const { caps } = useSession();
  const live = view.phase === 'live';
  const typing = live && !view.control;
  return (
    <div className={css.controls}>
      {onFull && (
        <div className={css.keys}>
          <Button icon={full ? IconMinimize : IconMaximize} onClick={onFull}>{full ? 'Leave full screen' : 'Full screen'}</Button>
          <Button icon={input.zoomed ? IconZoomOut : IconZoomIn} onClick={() => stage?.surface.toggleZoom()}>{input.zoomed ? 'Whole picture' : 'Larger'}</Button>
        </div>
      )}
      {monitors && <Group title="Monitors">{monitors}</Group>}
      <Group title="Quality">
        <Segmented label="Quality" value={kept.quality} onChange={(quality) => keep({ quality })}
          options={[{ v: 'auto', label: 'Auto' }, { v: 'sharp', label: 'Sharp text' }, { v: 'smooth', label: 'Smooth' }]} />
      </Group>
      {onPaste && <Group title="Keys"><Combos stage={stage} typing={typing} onKey={onKey} /></Group>}
      {onPaste && (
        <Group title="Clipboard">
          <div className={css.keys}>
            <Button disabled={!typing} onClick={onPaste}>Paste to {pc.name}</Button>
            <Button disabled={!typing} onClick={onCopy}>Copy from {pc.name}</Button>
          </div>
        </Group>
      )}
      <Section>
        {isPhone && <Row title="Fingers" value={kept.mode === 'touch' ? 'Touch' : 'Trackpad'} onClick={onFingers} />}
        {live && <Row title={view.direct ? DIRECT : RELAY_LONG} note={view.direct ? `Between this device and ${pc.name}` : undefined} />}
        {live && stage && <DataRow stage={stage} quality={kept.quality} />}
        {Boolean(caps.sound_out) && Boolean(caps.own) && canListen() && (
          <Row title="Listen" note={`What ${pc.name} plays`} end={<Toggle label="Listen" checked={view.listening} disabled={!live} onChange={(on) => stage?.viewer.listen(on)} />} />
        )}
        {isPhone && kept.mode === 'trackpad' && (
          <Row title="Whole" note="The picture does not come closer when it gets more room"
            end={<Toggle label="Whole" checked={kept.whole} onChange={(whole) => keep({ whole })} />} />
        )}
        {canCatch() && (
          <Row title="Relative mouse" note="For games and 3D. Escape ends it."
            end={<Toggle label="Relative mouse" checked={input.relative} disabled={!typing} onChange={(on) => stage?.catchMouse(on)} />} />
        )}
        {IS_MAC && <Row title="⌘ acts as Ctrl" end={<Toggle label="⌘ acts as Ctrl" checked={kept.cmdIsCtrl} onChange={(on) => keep({ cmdIsCtrl: on })} />} />}
        {pc.shared && typing && (
          <Row title="Only look" note="Your input stops"
            end={<Toggle label="Only look" checked={false} onChange={() => { stage?.viewer.send({ t: 'give_control' }); onKey?.(); }} />} />
        )}
        {inTelegram && !isPhone && (
          <Row title="Open in browser" note={`Every key goes to ${pc.name} there. The browser is connected separately once.`} icon={IconArrowUpRight} onClick={() => openInBrowser(pc.name)} />
        )}
      </Section>
    </div>
  );
}
