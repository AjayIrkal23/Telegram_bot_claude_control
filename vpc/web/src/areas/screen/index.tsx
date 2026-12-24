import { IconDeviceDesktop } from '@tabler/icons-react';
import type { AreaDef } from '../../core/index.ts';
import { ScreenPage } from './ScreenPage.tsx';

const area: AreaDef = {
  id: 'screen', tab: 'screen', title: 'Screen', icon: IconDeviceDesktop, order: 20, Page: ScreenPage,
  search: [{ label: 'Live screen', words: 'monitor picture watch remote control mouse trackpad keyboard clipboard paste copy listen', path: ['screen'] }],
};
export default area;
