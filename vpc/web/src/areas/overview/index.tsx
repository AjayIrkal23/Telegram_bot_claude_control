import { IconGauge } from '@tabler/icons-react';
import { QuickGrid, Screen, type AreaDef } from '../../core/index.ts';
import { CpuPage } from './Cpu.tsx';
import { DisksPage } from './Disks.tsx';
import { GpuPage } from './Gpu.tsx';
import { MemoryPage } from './Memory.tsx';
import css from './overview.module.css';
import { Tiles } from './Tiles.tsx';
import { TopList } from './TopList.tsx';
import { Verdict } from './Verdict.tsx';

const DETAIL: Record<string, () => React.ReactElement> = { cpu: CpuPage, memory: MemoryPage, gpu: GpuPage, disks: DisksPage };

/** The tab Overview: what needs him and the quick switches, the figures, the busiest programs; `rest` names a page of one figure. */
function Overview({ rest }: { rest: string[] }) {
  const Detail = DETAIL[rest[0]];
  if (Detail) return <Detail />;
  return (
    <Screen wide>
      <div className={css.board}>
        <div className={css.first}>
          <Verdict />
          <div className={css.switches}><QuickGrid where="overview" /></div>
        </div>
        <Tiles />
        <div className={css.busiest}><TopList by="cpu" most={5} brief /></div>
      </div>
    </Screen>
  );
}

const part = (label: string, words: string, id: string) => ({ label, words, path: ['overview', id] });

const area: AreaDef = {
  id: 'overview', tab: 'overview', title: 'Overview', icon: IconGauge, order: 10, Page: Overview,
  search: [
    part('CPU', 'processor load cores frequency temperature', 'cpu'),
    part('Memory', 'ram swap', 'memory'),
    part('Graphics', 'gpu nvidia video card vram', 'gpu'),
    part('Disks and sensors', 'storage space full health smart temperature fan power', 'disks'),
  ],
};
export default area;
