import { serves, systemOf } from '../system.ts';
import type { Tab } from '../types/area.ts';
import type { LinkState } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';

/** The five parts of a PC, in the order of the tab bar. */
const TABS: { id: Tab; title: string }[] = [
  { id: 'overview', title: 'Overview' }, { id: 'screen', title: 'Screen' }, { id: 'terminal', title: 'Terminal' }, { id: 'files', title: 'Files' },
  { id: 'settings', title: 'Settings' },
];

/** Those that this PC has, in the words of its system. */
export const tabsOf = (pc: Pc, state?: LinkState) => TABS
  .filter(({ id }) => id === 'settings' || serves(state, id))
  .map((tab) => (tab.id === 'terminal' ? { ...tab, title: systemOf(pc, state).terminal } : tab));

export const GROUPS = [
  { id: 'network', title: 'Network' }, { id: 'devices', title: 'Devices' }, { id: 'system', title: 'System' }, { id: 'desktop', title: 'Desktop' },
] as const;
