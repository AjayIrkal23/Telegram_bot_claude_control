import { Choice, Row, Section, Sheet, Toggle, usePc } from '../../core/index.ts';
import { change, mirror, modeFor, modeOf, moveBeside, nameOf, nearest, scalesOf, type Item, type Side } from './displayModel.ts';
import type { Mode, Monitor } from './types.ts';
import css from './desktop.module.css';

/** By Mutter's number of the transform, with the words of GNOME's own settings: 1 is "Portrait Right" there. */
const TURNS = ['Landscape', 'Portrait right', 'Upside down', 'Portrait left'];
const SIDES: { v: Side; word: string }[] = [
  { v: 'left', word: 'Left of' }, { v: 'right', word: 'Right of' }, { v: 'above', word: 'Above' }, { v: 'below', word: 'Below' },
];
const percent = (scale: number) => `${Math.round(scale * 100)} %`;

type Props = {
  connector: string | null; items: Item[]; monitors: Monitor[]; layoutMode: number;
  /** All monitors of this desk have the same scale: X11 without fractional scaling. */
  oneScale?: boolean;
  onChange: (items: Item[]) => void; onClose: () => void;
};

/** Everything of one monitor: on, main, resolution, rate, scale, orientation, mirror and place. A mirror has only its rate of its own. */
export function MonitorSheet({ connector, items, monitors, layoutMode, oneScale = false, onChange, onClose }: Props) {
  const pc = usePc();
  const item = items.find((one) => one.connector === connector);
  const monitor = monitors.find((one) => one.connector === connector);
  if (!item || !monitor) return null;
  const mode = modeOf(item, monitors) ?? monitor.modes[0];
  const set = (patch: Partial<Item>) => onChange(change(items, item.connector, patch, monitors, layoutMode, oneScale));
  const chooseMode = (next: Mode) => set({ mode: next.id, ...(item.mirror_of ? {} : { scale: nearest(next.scales, item.scale) }) });
  const sizes = new Map(monitor.modes.map((m) => [`${m.w} × ${m.h}`, m]));
  const rates = monitor.modes.filter((m) => m.w === mode.w && m.h === mode.h);
  const scales = scalesOf(item, items, monitors, oneScale);
  const others = items.filter((one) => one.enabled && !one.mirror_of && one.connector !== item.connector);
  const name = (other: string) => {
    const found = monitors.find((m) => m.connector === other);
    return found ? nameOf(found, monitors) : other;
  };
  const onlyOne = items.filter((one) => one.enabled).length === 1;
  // A mirror takes the mode of the same size: without one, choosing that monitor would do nothing.
  const targets = others.filter((other) => modeFor(item, modeOf(other, monitors), monitors));

  return (
    <Sheet open onClose={onClose} title={nameOf(monitor, monitors)} pc={pc.name}>
      <i className={css.named} hidden />
      <Section>
        <Row title="Use this monitor" note={onlyOne && item.enabled ? 'The only one that is on stays on.' : monitor.connector}
          end={<Toggle label="Use this monitor" checked={item.enabled} disabled={onlyOne && item.enabled} onChange={(on) => set({ enabled: on })} />} />
        {item.enabled && !item.mirror_of && (
          <Row title="Main display" end={<Toggle label="Main display" checked={item.primary} disabled={item.primary} onChange={() => set({ primary: true })} />} />
        )}
      </Section>
      {item.enabled && (
        <Section>
          {!item.mirror_of && (
            <Choice label="Resolution" value={`${mode.w} × ${mode.h}`} options={[...sizes.keys()].map((v) => ({ v, label: v }))}
              onChange={(v) => chooseMode(modeFor(item, sizes.get(v), monitors)!)} />
          )}
          <Choice label="Refresh rate" value={mode.id} options={rates.map((m) => ({ v: m.id, label: `${m.hz} Hz` }))}
            onChange={(id) => chooseMode(rates.find((m) => m.id === id)!)} />
          {!item.mirror_of && (
            <>
              <Choice label="Scale" value={nearest(scales, item.scale)} options={scales.map((v) => ({ v, label: percent(v) }))} onChange={(scale) => set({ scale })}
                note={oneScale && others.length > 0 ? 'The same on every monitor of this PC.' : undefined} />
              <Choice label="Orientation" value={item.transform} options={TURNS.map((label, v) => ({ v, label }))} onChange={(transform) => set({ transform })} />
            </>
          )}
          {targets.length > 0 && (
            <Choice label="Mirror" value={item.mirror_of ?? ''} options={[{ v: '', label: 'No' }, ...targets.map((o) => ({ v: o.connector, label: name(o.connector) }))]}
              onChange={(target) => onChange(mirror(items, item.connector, target || undefined, monitors, layoutMode, oneScale))} />
          )}
          {others.length > 0 && !targets.length && <Row title="Mirror" absent="No other monitor shows a size that this one has." />}
          {!item.mirror_of && others.length > 0 && (
            <Choice label="Move" value="" options={others.flatMap((o) => SIDES.map((s) => ({ v: `${s.v} ${o.connector}`, label: `${s.word} ${name(o.connector)}` })))}
              onChange={(v) => {
                const [side, other] = String(v).split(' ');
                onChange(moveBeside(items, item.connector, side as Side, other, monitors, layoutMode));
              }} />
          )}
        </Section>
      )}
    </Sheet>
  );
}
