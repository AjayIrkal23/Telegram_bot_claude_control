import { Choice, Row, Section, Sheet, Toggle, usePc } from '../../core/index.ts';
import { change, mirror, modeOf, moveBeside, type Item, type Side } from './displayModel.ts';
import type { Monitor } from './types.ts';

const TURNS = ['Landscape', 'Portrait left', 'Upside down', 'Portrait right'];
const SIDES: { v: Side; word: string }[] = [
  { v: 'left', word: 'Left of' }, { v: 'right', word: 'Right of' }, { v: 'above', word: 'Above' }, { v: 'below', word: 'Below' },
];
const percent = (scale: number) => `${Math.round(scale * 100)} %`;
const nearest = (scales: number[], wanted: number) => scales.reduce((best, s) => (Math.abs(s - wanted) < Math.abs(best - wanted) ? s : best), scales[0]);

type Props = {
  connector: string | null; items: Item[]; monitors: Monitor[]; layoutMode: number;
  onChange: (items: Item[]) => void; onClose: () => void;
};

/** Everything of one monitor: on, main, resolution, rate, scale, orientation, mirror and place. */
export function MonitorSheet({ connector, items, monitors, layoutMode, onChange, onClose }: Props) {
  const pc = usePc();
  const item = items.find((one) => one.connector === connector);
  const monitor = monitors.find((one) => one.connector === connector);
  if (!item || !monitor) return null;
  const mode = modeOf(item, monitors) ?? monitor.modes[0];
  const set = (patch: Partial<Item>) => onChange(change(items, item.connector, patch, monitors, layoutMode));
  const chooseMode = (id: string) => {
    const next = monitor.modes.find((m) => m.id === id)!;
    set({ mode: id, scale: nearest(next.scales, item.scale) });
  };
  const sizes = [...new Map(monitor.modes.map((m) => [`${m.w} × ${m.h}`, m])).entries()];
  const rates = monitor.modes.filter((m) => m.w === mode.w && m.h === mode.h);
  const others = items.filter((one) => one.enabled && !one.mirror_of && one.connector !== item.connector);
  const name = (other: string) => monitors.find((m) => m.connector === other)?.name ?? other;
  const onlyOne = items.filter((one) => one.enabled).length === 1;

  return (
    <Sheet open onClose={onClose} title={monitor.name} pc={pc.name}>
      <Section>
        <Row title="Use this monitor" note={onlyOne && item.enabled ? 'The only one that is on stays on.' : monitor.connector}
          end={<Toggle label="Use this monitor" checked={item.enabled} disabled={onlyOne && item.enabled} onChange={(on) => set({ enabled: on })} />} />
        {item.enabled && !item.mirror_of && (
          <Row title="Main display" end={<Toggle label="Main display" checked={item.primary} disabled={item.primary} onChange={() => set({ primary: true })} />} />
        )}
      </Section>
      {item.enabled && (
        <Section>
          <Choice label="Resolution" value={`${mode.w} × ${mode.h}`} options={sizes.map(([v]) => ({ v, label: v }))}
            onChange={(v) => chooseMode(sizes.find(([size]) => size === v)![1].id)} />
          <Choice label="Refresh rate" value={mode.id} options={rates.map((m) => ({ v: m.id, label: `${m.hz} Hz` }))} onChange={chooseMode} />
          <Choice label="Scale" value={nearest(mode.scales, item.scale)} options={mode.scales.map((v) => ({ v, label: percent(v) }))}
            onChange={(scale) => set({ scale })} />
          <Choice label="Orientation" value={item.transform} options={TURNS.map((label, v) => ({ v, label }))} onChange={(transform) => set({ transform })} />
          {others.length > 0 && (
            <Choice label="Mirror" value={item.mirror_of ?? ''} options={[{ v: '', label: 'No' }, ...others.map((o) => ({ v: o.connector, label: name(o.connector) }))]}
              onChange={(target) => onChange(mirror(items, item.connector, target || undefined, monitors, layoutMode))} />
          )}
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
