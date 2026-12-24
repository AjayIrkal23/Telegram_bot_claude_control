import { IconFolder } from '@tabler/icons-react';
import { lazy, Suspense } from 'react';
import { Loading, type AreaDef } from '../../core/index.ts';
import { Strip } from './transfers/Strip.tsx';

const Page = lazy(() => import('./FilesPage.tsx'));

const area: AreaDef = {
  id: 'files', tab: 'files', title: 'Files', icon: IconFolder, order: 40, Strip,
  Page: ({ rest }) => <Suspense fallback={<Loading />}><Page rest={rest} /></Suspense>,
  search: [
    { label: 'Transfers', words: 'upload download send receive copy files history', path: ['files', 'transfers'] },
    { label: 'Files for the chat', words: 'telegram bot allow stop end take', path: ['files', 'chat-files'] },
  ],
};
export default area;
