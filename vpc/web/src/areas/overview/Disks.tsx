import { Badge, ErrorState, formatRate, Loading, Meter, Row, Screen, Section, useTopic } from '../../core/index.ts';
import type { Live, Slow } from '../system/types.ts';
import { degrees, diskPct, percent, usedOf } from './figures.ts';
import css from './overview.module.css';

/** Disks with their fill and health, and the temperatures and fans of the whole PC. */
export function DisksPage() {
  const slow = useTopic<Slow>('slow');
  const live = useTopic<Live>('live');
  const data = slow.data;
  return (
    <Screen title="Disks and sensors">
      {!data && (slow.error ? <ErrorState error={slow.error} /> : <Loading />)}
      {data && (
        <>
          <Section title="Disks">
            {data.disks.map((disk) => (
              <div key={disk.mount}>
                <Row title={disk.mount} note={`${disk.fs}, ${usedOf(disk.used, disk.total)}`} value={percent(diskPct(disk))} mono />
                <div className={css.meter}><Meter value={diskPct(disk)} label={`${disk.mount} used`} /></div>
              </div>
            ))}
            {live.data && <Row title="Activity" value={`${formatRate(live.data.disk.read_bps)} read, ${formatRate(live.data.disk.write_bps)} written`} />}
          </Section>
          <Section title="Health" note={data.smart.length ? undefined : 'No disk reports its health.'}>
            {data.smart.map((disk) => (
              <Row key={disk.dev} title={disk.dev} mono
                note={`${disk.used_pct} % of its life used, ${disk.spare_pct} % spare, ${disk.media_errors} media errors`}
                value={disk.warning ? <Badge tone="danger">warning</Badge> : 'good'} />
            ))}
          </Section>
          <Section title="Temperatures">
            {data.temps.map((sensor, i) => <Row key={`${sensor.label}-${i}`} title={sensor.label} value={degrees(sensor.c)} />)}
          </Section>
          {(data.fans.length > 0 || data.power_w !== undefined) && (
            <Section title={data.power_w === undefined ? 'Fans' : 'Fans and power'}>
              {data.fans.map((fan, i) => <Row key={`${fan.label}-${i}`} title={fan.label} value={fan.rpm === undefined ? percent(fan.pct) : `${fan.rpm} rpm`} />)}
              {data.power_w !== undefined && <Row title="Power of the server" value={`${data.power_w} W`} />}
            </Section>
          )}
        </>
      )}
    </Screen>
  );
}
