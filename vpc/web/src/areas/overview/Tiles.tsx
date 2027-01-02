import { formatBytes, Spark, Tile, useLinkState, usePc } from '../../core/index.ts';
import { courseText } from '../../core/pages/course.ts';
import { freeOf } from '../../core/pages/needs.ts';
import { Trouble } from '../system/Trouble.tsx';
import type { Live, Slow } from '../system/types.ts';
import { degrees, diskPct, mega, percent, usedOf } from './figures.ts';
import { useCourse, useMinute } from './history.ts';
import css from './overview.module.css';
import { useAsked } from './useAsked.ts';
import { useOpen } from './useOpen.ts';

/** The figures of the PC: the processor as a course, the others as rows of a table; each opens its page. Old values are greyed, and why stands above them. */
export function Tiles() {
  const pc = usePc();
  const open = useOpen();
  const live = useAsked<Live>('live');
  const slow = useAsked<Slow>('slow');
  const minute = useMinute(pc.name, live.data, live.stale);
  const course = useCourse(pc.name, live.data, live.stale, slow.error ? undefined : slow.data?.course);
  const data = live.data;

  const gpus = data?.gpu ?? [];
  const utils = gpus.flatMap((gpu) => (gpu.util === null ? [] : [gpu.util]));
  const vram = gpus.reduce((sum, gpu) => sum + (gpu.mem_used ?? 0), 0);
  const disks = slow.data?.disks ?? [];
  const root = disks.find(({ mount }) => mount === '/' || /^C:/i.test(mount)) ?? disks[0];
  // The course has one value for six seconds: of a PC that has just started, or an older one, less than a minute of it is known. Then each reading is drawn.
  const long = course.length >= 10;
  const line = long ? course : minute.map(({ cpu }) => cpu.pct);
  const said = long || !line.length ? courseText(course) : `highest ${Math.round(Math.max(...line))} %`;
  // While the PC is still being asked, a figure waits as the switches above do; "—" says that there is none.
  const { state } = useLinkState();
  const none = (topic: { data: unknown; error: unknown }) =>
    (!topic.data && !topic.error && state !== 'offline' ? <i className={css.wait} role="img" aria-label="Loading" /> : '—');

  return (
    <div>
      {/* That the PC is locked says the sentence at the top. */}
      {live.error?.code !== 'locked' && <Trouble error={live.error} again={live.again} />}
      <div className={css.old} data-stale={(live.stale && data !== null) || undefined}>
        <button type="button" className={css.course} onClick={open(['overview', 'cpu'])}>
          <span>CPU <small>{said}</small></span><b>{data ? percent(data.cpu.pct) : none(live)}</b>
          <Spark values={line} room={long ? course.length : 60} most={100} label="Course of the processor" />
        </button>
        <Tile label="Memory" value={data ? usedOf(data.mem.used, data.mem.total) : none(live)} onClick={open(['overview', 'memory'])} />
        {(!data || gpus.length > 0) && (
          <Tile label={gpus.length > 1 ? `Graphics ×${gpus.length}` : 'Graphics'} note={vram ? `VRAM ${(vram / 1024 ** 3).toFixed(1)} GB` : undefined}
            value={data ? percent(utils.length ? Math.max(...utils) : null) : none(live)} onClick={open(['overview', 'gpu'])} />
        )}
        {data?.cpu.temp_c !== null && <Tile label="Temperature" value={data ? degrees(data.cpu.temp_c) : none(live)} onClick={open(['overview', 'cpu'])} />}
        <div className={css.network}>
          <Tile label="Network" value={data ? `↓${mega(data.net.rx_bps)} ↑${mega(data.net.tx_bps)} MB/s` : none(live)} onClick={open(['settings', 'usage'])}>
            <Spark values={minute.map(({ net }) => net.rx_bps)} second={minute.map(({ net }) => net.tx_bps)} label="Course of the last minute" height={24} />
          </Tile>
        </div>
      </div>
      {/* At the part that is old: the disk. */}
      {!live.error && slow.error?.code !== 'locked' && <Trouble error={slow.error} again={slow.again} />}
      <div className={css.old} data-stale={(slow.stale && slow.data !== null) || undefined}>
        <Tile label={root ? `Disk ${root.mount}` : 'Disk'} note={root ? `${formatBytes(freeOf(root))} free` : undefined}
          value={root ? percent(diskPct(root)) : slow.data ? <span className={css.unread}>not reported</span> : none(slow)} onClick={open(['overview', 'disks'])} />
      </div>
    </div>
  );
}
