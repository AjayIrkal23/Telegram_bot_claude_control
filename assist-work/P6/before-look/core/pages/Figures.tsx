import { IconArrowDown, IconArrowUp } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { Meter, Spark } from '../kit/Figures.tsx';
import { formatAgo, formatBytes } from '../lib/format.ts';
import { useLink, useNow, useTopicState } from '../state/hooks.ts';
import css from './card.module.css';

type Live = { cpu: { pct: number }; mem: { total: number; used: number }; net: { rx_bps: number; tx_bps: number } };

/** Megabytes a second, one decimal below 10: three figures have to stand side by side on a phone. */
const mega = (bytes: number) => { const value = bytes / 1024 ** 2; return value < 9.95 ? value.toFixed(1) : String(Math.round(value)); };
const short = (bytes: number) => formatBytes(bytes).replace(/ .*/, '');

/** CPU, memory and network of a card. Without values they are dashes; old ones are greyed and say how old they are. */
export function Figures() {
  const { data, stale, at } = useTopicState('live');
  const live = data as Live | null;
  const now = useNow(stale && at !== null, 15_000);
  const link = useLink();
  const [past, setPast] = useState<{ rx: number[]; tx: number[] }>({ rx: [], tx: [] });
  useEffect(() => {
    if (!link) return undefined;
    // Every value counts for the line, also those that come between two drawings.
    const handle = link.topic('live');
    return handle.subscribe(() => {
      const { data: next, stale: old } = handle.get();
      if (next && !old) setPast(({ rx, tx }) => ({ rx: [...rx, (next as Live).net.rx_bps].slice(-60), tx: [...tx, (next as Live).net.tx_bps].slice(-60) }));
    });
  }, [link]);
  const cpu = live ? Math.round(live.cpu.pct) : null;
  const memory = live ? (live.mem.used / live.mem.total) * 100 : null;
  return (
    <div className={css.figures} data-stale={(stale && live !== null) || undefined}>
      <div>
        <p>CPU</p>
        <b>{cpu ?? '—'}{cpu !== null && <small> %</small>}</b>
        <Meter value={cpu} label="CPU" />
      </div>
      <div>
        <p>Memory</p>
        <b>{live ? short(live.mem.used) : '—'}{live && <small> of {formatBytes(live.mem.total)}</small>}</b>
        <Meter value={memory} label="Memory" text={live ? `${formatBytes(live.mem.used)} of ${formatBytes(live.mem.total)}` : undefined} />
      </div>
      <div>
        <p>Network, MB/s</p>
        <b className={css.net}>
          <IconArrowDown size={15} stroke={2.4} aria-label="received" />{live ? mega(live.net.rx_bps) : '—'}
          <IconArrowUp size={15} stroke={2.4} aria-label="sent" />{live ? mega(live.net.tx_bps) : '—'}
        </b>
        <Spark values={past.rx} second={past.tx} label="Network in the last minute" height={12} />
      </div>
      {stale && at !== null && <p className={css.age}>Values from {formatAgo(at / 1000, now / 1000)}</p>}
    </div>
  );
}
