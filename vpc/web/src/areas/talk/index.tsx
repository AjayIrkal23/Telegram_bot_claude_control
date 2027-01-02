import { IconPhone } from '@tabler/icons-react';
import type { AreaDef } from '../../core/index.ts';
import { TalkButton } from './TalkButton.tsx';
import { TalkPage } from './TalkPage.tsx';
import { TalkStrip } from './TalkStrip.tsx';

/** Talking with the room at a PC: a page inside the tab Overview, so it has no entry among the settings and none on Home. */
const area: AreaDef = {
  id: 'talk', tab: 'overview', title: 'Talk', icon: IconPhone, order: 12, needs: ['talk'], Page: TalkPage,
  quick: [{ order: 1, Component: TalkButton, needs: ['talk'] }],
  search: [{ label: 'Talk', words: 'speak call intercom room microphone', path: ['overview', 'talk'] }],
  Strip: TalkStrip,
};
export default area;
