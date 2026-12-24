import { IconActivity, IconCpu, IconDeviceSdCard, IconGridDots, IconNetwork, IconRobot, IconServer2 } from '@tabler/icons-react';
import { formatBytes, go, Meter, Spark, Tile, usePc, useSession, useTopic } from '../../core/index.ts';
import type { Live, Procs, Slow } from '../system/types.ts';
import { diskPct, mega, percent, usedOf } from './figures.ts';
import { useHistory } from './history.ts';
import css from './overview.module.css';

/** The figures of the PC: each tile opens its page. Old values are greyed. */
export function Tiles() {
  const pc = usePc();
  const { caps } = useSession();
  const live = useTopic<Live>('live');
  const slow = useTopic<Slow>('slow');
  const procs = useTopic<Procs>('procs', { sort: 'cpu', top: 2 });
  const rx = useHistory(live.data, live.stale, (l) => l.net.rx_bps);
  const tx = useHistory(live.data, live.stale, (l) => l.net.tx_bps);
  const data = live.data;
  const open = (...to: string[]) => () => go([pc.name, ...to]);

  const gpus = data?.gpu ?? [];
  const busiest = gpus.length ? Math.max(...gpus.map((gpu) => gpu.util ?? 0)) : null;
  const vram = gpus.reduce((sum, gpu) => sum + (gpu.mem_used ?? 0), 0);
  const root = slow.data?.disks.find((disk) => disk.mount === '/') ?? slow.data?.disks[0];
  const top = procs.data?.rows ?? [];
  const running = slow.data?.claude_sessions;

  return (
    <div className={css.tiles} data-stale={(live.stale && data !== null) || undefined}>
      <Tile label="CPU" icon={IconCpu} value={data ? Math.round(data.cpu.pct) : '—'} unit={data ? '%' : undefined}
        note={data?.cpu.temp_c === null || !data ? undefined : `${Math.round(data.cpu.temp_c)} °C`} onClick={open('overview', 'cpu')}>
        <Meter value={data?.cpu.pct ?? null} label="CPU" />
      </Tile>
      <Tile label="Memory" icon={IconDeviceSdCard} value={data ? formatBytes(data.mem.used) : '—'} note={data ? `of ${formatBytes(data.mem.total)}` : undefined}
        onClick={open('overview', 'memory')}>
        <Meter value={data ? (100 * data.mem.used) / data.mem.total : null} label="Memory" text={data ? usedOf(data.mem.used, data.mem.total) : undefined} />
      </Tile>
      {(!data || gpus.length > 0) && (
        <Tile label={gpus.length > 1 ? `GPU ×${gpus.length}` : 'GPU'} icon={IconGridDots} value={busiest === null ? '—' : Math.round(busiest)}
          unit={busiest === null ? undefined : '%'} note={data && vram ? `${(vram / 1024 ** 3).toFixed(1)} GB` : undefined} onClick={open('overview', 'gpu')}>
          <Meter value={busiest} label="Graphics unit" text={`${percent(busiest)}${vram ? `, ${(vram / 1024 ** 3).toFixed(1)} GB in use` : ''}`} />
        </Tile>
      )}
      <Tile label="Network" icon={IconNetwork} value={data ? <span className={css.net}>↓{mega(data.net.rx_bps)} ↑{mega(data.net.tx_bps)}</span> : '—'}
        note="MB/s" onClick={open('settings', 'usage')}>
        <Spark values={rx} second={tx} label="Network in the last minute" height={12} />
      </Tile>
      <Tile label={root ? `Disk ${root.mount}` : 'Disk'} icon={IconServer2} value={root ? diskPct(root) : '—'} unit={root ? '%' : undefined} onClick={open('overview', 'disks')}>
        <Meter value={root ? diskPct(root) : null} label="Disk" />
      </Tile>
      <Tile label="Top programs" icon={IconActivity} onClick={open('settings', 'processes')}
        value={<span className={css.top} data-cut>{top[0] ? `${top[0].name} ${percent(top[0].cpu)}` : '—'}</span>}>
        <span className={css.second} data-cut>{top[1] ? `${top[1].name} ${percent(top[1].cpu)}` : ' '}</span>
      </Tile>
      {Boolean(caps.claude) && (
        <div className={css.whole}>
          <Tile label="Claude" icon={IconRobot} value={running === undefined ? '—' : `${running} running`} onClick={open('settings', 'claude')} />
        </div>
      )}
    </div>
  );
}
