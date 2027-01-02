import { Spark, Tile } from '../kit/Figures.tsx';
import { formatRate, formatTime } from '../lib/format.ts';
import { go } from '../state/nav.ts';
import type { Facts } from '../types/home.ts';
import type { Pc } from '../types/pc.ts';
import { courseOf, courseText, ROOM } from './course.ts';
import css from './figures.module.css';
import { room } from './needs.ts';

const percent = (value: number): string => `${Math.round(value)} %`;
/** What a PC does now, one row for each figure. What it does not have, as graphics or a sensor, has no row. */
export function figuresOf({ live, free }: Facts): { label: string; value: string; path: string[] }[] {
  const row = (label: string, value: string | null, path: string[]) => (value === null ? [] : [{ label, value, path }]);
  const gpu = live?.gpu.reduce<number | null>((most, { util }) => (util === null ? most : Math.max(most ?? 0, util)), null) ?? null;
  return [
    ...row('CPU', live ? percent(live.cpu.pct) : '—', ['overview', 'cpu']),
    ...row('Memory', live ? percent((100 * live.mem.used) / live.mem.total) : '—', ['overview', 'memory']),
    ...row('Temperature', typeof live?.cpu.temp_c === 'number' ? `${Math.round(live.cpu.temp_c)} °C` : null, ['overview', 'cpu']),
    ...row('Network', live ? formatRate(live.net.rx_bps + live.net.tx_bps) : '—', ['settings', 'usage']),
    ...row('Disk', free === null ? null : `${room(free)} free`, ['overview', 'disks']),
    ...row('Graphics', gpu === null ? null : percent(gpu), ['overview', 'gpu']),       // last: two PCs of which one has none still have their rows on one line
  ];
}

/** The figures of a PC under its name, where there is room: the processor as a course over ten minutes, the others as rows. */
export function Figures({ pc, facts }: { pc: Pc; facts: Facts }) {
  const values = courseOf(pc.name);
  const [cpu, ...others] = figuresOf(facts);
  const old = facts.stale && facts.live !== null;
  return (
    <div className={css.figures} data-old={old || undefined}>
      <button type="button" className={css.course} onClick={() => go([pc.name, ...cpu.path])}>
        <span>CPU <small>{old && facts.at !== null ? `at ${formatTime(facts.at / 1000)}` : courseText(values)}</small></span><b>{cpu.value}</b>
        <Spark values={values} room={ROOM} most={100} height={112} label={`CPU, ${courseText(values)}`} />
      </button>
      {others.map(({ label, value, path }) => <Tile key={label} label={label} value={value} onClick={() => go([pc.name, ...path])} />)}
    </div>
  );
}
