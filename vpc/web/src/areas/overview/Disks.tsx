import { formatBytes, formatRate, Meter, Row, Screen, Section, useTopic } from '../../core/index.ts';
import { freeOf } from '../../core/pages/needs.ts';
import { Trouble } from '../system/Trouble.tsx';
import type { Live, Slow } from '../system/types.ts';
import { degrees, diskPct, parts, percent, usedOf } from './figures.ts';
import css from './overview.module.css';
import { Silent } from './Silent.tsx';
import { Unread } from './Unread.tsx';
import { useAsked } from './useAsked.ts';

/** Disks with their fill and health, and the temperatures and fans of the whole PC. */
export function DisksPage() {
  const slow = useAsked<Slow>('slow');
  const live = useTopic<Live>('live');
  const data = slow.data;
  return (
    <Screen title="Disks and sensors" wide>
      {data && <Silent />}
      {!data && <Unread error={slow.error} again={slow.again} />}
      {data && <Trouble error={slow.error} again={slow.again} />}
      {data && (
        <div className={css.old} data-stale={slow.stale || undefined}>
          <div className={css.pair}>
            <div>
              <Section title="Disks" note={data.disks.length ? undefined : 'No disk reports how full it is.'}>
                {data.disks.map((disk) => (
                  <div key={disk.mount}>
                    <Row title={disk.mount} note={parts(`${usedOf(disk.used, disk.total)} used`, `${formatBytes(freeOf(disk))} free`, disk.fs)} value={percent(diskPct(disk))} mono />
                    <div className={css.meter}><Meter value={diskPct(disk)} label={`${disk.mount} used`} /></div>
                  </div>
                ))}
                {live.data && <Row title="Reading" value={formatRate(live.data.disk.read_bps)} />}
                {live.data && <Row title="Writing" value={formatRate(live.data.disk.write_bps)} />}
              </Section>
              <Section title="Health" note={data.smart.length ? undefined : 'No disk reports its health.'}>
                {data.smart.map((disk) => (
                  <Row key={disk.dev} title={disk.dev} mono
                    note={`${disk.used_pct} % of its life used, ${disk.spare_pct} % spare, ${disk.media_errors} media errors`}
                    value={disk.warning ? <span className={css.warn}>warning</span> : 'good'} />
                ))}
              </Section>
            </div>
            <div>
              <Section title="Temperatures" note={data.temps.length ? undefined : 'No sensor reports a temperature.'}>
                {data.temps.map((sensor, i) => <Row key={`${sensor.label}-${i}`} title={sensor.label} value={degrees(sensor.c)} />)}
              </Section>
              {(data.fans.length > 0 || data.power_w !== undefined) && (
                <Section title={!data.fans.length ? 'Power' : data.power_w === undefined ? 'Fans' : 'Fans and power'}>
                  {data.fans.map((fan, i) => <Row key={`${fan.label}-${i}`} title={fan.label} value={fan.rpm === undefined ? percent(fan.pct) : `${fan.rpm} rpm`} />)}
                  {data.power_w !== undefined && <Row title="Power of the server" value={`${data.power_w} W`} />}
                </Section>
              )}
            </div>
          </div>
        </div>
      )}
    </Screen>
  );
}
