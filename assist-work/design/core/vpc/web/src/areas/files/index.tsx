import { IconFolder } from '@tabler/icons-react';
import { lazy, Suspense } from 'react';
import { Loading, type AreaDef } from '../../core/index.ts';

const Page = lazy(() => import('./FilesPage.tsx'));

const area: AreaDef = {
  id: 'files', tab: 'files', title: 'Files', icon: IconFolder, order: 40,
  Page: ({ rest }) => <Suspense fallback={<Loading />}><Page rest={rest} /></Suspense>,
};
export default area;
