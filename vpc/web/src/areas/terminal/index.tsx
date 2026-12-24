import { IconTerminal2 } from '@tabler/icons-react';
import { lazy, Suspense } from 'react';
import { Loading, type AreaDef } from '../../core/index.ts';

// xterm.js is not in the first load of the app: it comes when a terminal is on view.
const Page = lazy(() => import('./TerminalPage.tsx'));

const area: AreaDef = {
  id: 'terminal', tab: 'terminal', title: 'Terminal', icon: IconTerminal2, order: 30,
  Page: ({ rest }) => <Suspense fallback={<Loading shape="block" />}><Page rest={rest} /></Suspense>,
};
export default area;
