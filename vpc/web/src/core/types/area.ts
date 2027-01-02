import type { ComponentType, FC } from 'react';
import type { PcName } from './pc.ts';

/** A quick switch: its place in the grid, the caps it needs, on whose Home card it also stands (`own`: PCs that are not shared). */
export type Quick = {
  order: number; Component: FC<{ where: 'overview' | 'home' }>; needs?: string[]; home?: 'all' | 'own' | 'shared';
};

export type Tab = 'overview' | 'screen' | 'terminal' | 'files' | 'settings';
export type Group = 'network' | 'devices' | 'system' | 'desktop';
/** Every Tabler icon fits, `FC` alone too. */
export type IconType = ComponentType<any>;

export type AreaDef = {
  id: string; tab: Tab; title: string; icon: IconType; order: number; group?: Group; needs?: string[];
  /** `search` with a `pc`: there is this entry on that PC only, a project for example. */
  Page: FC<{ rest: string[] }>; quick?: Quick[]; search?: { label: string; words: string; path: string[]; pc?: PcName }[];
  /** One line above the tabs of every page, for what goes on wherever he is. It draws nothing while there is nothing to say. */
  Strip?: FC;
  /** What stands at the right end of its row in the settings: "Home 5G", "2 failed". A few words, from topics that need no unlock, or nothing. */
  Value?: FC;
};
