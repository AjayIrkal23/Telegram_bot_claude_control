import { IconCode } from '@tabler/icons-react';
import { lazy, Suspense } from 'react';
import { Loading, type AreaDef } from '../../core/index.ts';

// The editor is not in the first load of the app: it comes when a file is opened.
const Page = lazy(() => import('./CodePage.tsx'));

const area: AreaDef = {
  id: 'code', tab: 'files', title: 'Code', icon: IconCode, order: 41,
  Page: ({ rest }) => <Suspense fallback={<Loading shape="block" />}><Page rest={rest} /></Suspense>,
  search: [{ label: 'Code', words: 'editor project source file edit git changes', path: ['files', 'code'] }],
};
export default area;
