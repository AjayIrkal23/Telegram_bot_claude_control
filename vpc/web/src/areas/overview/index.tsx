import { IconGauge } from '@tabler/icons-react';
import { QuickGrid, Screen, type AreaDef } from '../../core/index.ts';
import { CpuPage } from './Cpu.tsx';
import { DisksPage } from './Disks.tsx';
import { GpuPage } from './Gpu.tsx';
import { MemoryPage } from './Memory.tsx';
import css from './overview.module.css';
import { Tiles } from './Tiles.tsx';
import { Verdict } from './Verdict.tsx';

const DETAIL: Record<string, () => React.ReactElement> = { cpu: CpuPage, memory: MemoryPage, gpu: GpuPage, disks: DisksPage };

/** The tab Overview: what needs him, the quick switches and the figures; `rest` names a page of one figure. */
function Overview({ rest }: { rest: string[] }) {
  const Detail = DETAIL[rest[0]];
  if (Detail) return <Detail />;
  return (
    <Screen wide>
      <Verdict />
      <div className={css.grid}><QuickGrid where="overview" /></div>
      <Tiles />
    </Screen>
  );
}

const area: AreaDef = { id: 'overview', tab: 'overview', title: 'Overview', icon: IconGauge, order: 10, Page: Overview };
export default area;
