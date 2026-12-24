import {
  IconAdjustments, IconDeviceDesktop, IconDeviceDesktopFilled, IconFolder, IconFolderFilled, IconGauge, IconGaugeFilled, IconAdjustmentsFilled,
  IconTerminal2,
} from '@tabler/icons-react';
import { serves, systemOf } from '../system.ts';
import type { IconType, Tab } from '../types/area.ts';
import type { LinkState } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';

/** The five stations of a PC, in the order of the tab bar. */
const TABS: { id: Tab; title: string; icon: IconType; on: IconType }[] = [
  { id: 'overview', title: 'Overview', icon: IconGauge, on: IconGaugeFilled },
  { id: 'screen', title: 'Screen', icon: IconDeviceDesktop, on: IconDeviceDesktopFilled },
  { id: 'terminal', title: 'Terminal', icon: IconTerminal2, on: IconTerminal2 },
  { id: 'files', title: 'Files', icon: IconFolder, on: IconFolderFilled },
  { id: 'settings', title: 'Settings', icon: IconAdjustments, on: IconAdjustmentsFilled },
];

/** The stations that this PC has, in the words of its system. */
export const tabsOf = (pc: Pc, state?: LinkState) => TABS
  .filter(({ id }) => id === 'settings' || serves(state, id))
  .map((tab) => (tab.id === 'terminal' ? { ...tab, title: systemOf(pc, state).terminal } : tab));

export const GROUPS = [
  { id: 'network', title: 'Network' }, { id: 'devices', title: 'Devices' }, { id: 'system', title: 'System' }, { id: 'desktop', title: 'Desktop' },
] as const;
