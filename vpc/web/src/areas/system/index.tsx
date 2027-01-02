import { IconBox, IconFileText, IconList, IconPower, IconRefresh, IconSettingsCog, IconUsers } from '@tabler/icons-react';
import type { AreaDef } from '../../core/index.ts';
import { ContainersPage } from './ContainersPage.tsx';
import { LogsPage } from './LogsPage.tsx';
import { PowerPage } from './PowerPage.tsx';
import { ProcessesPage } from './ProcessesPage.tsx';
import { QUICK } from './quick.tsx';
import { ServicesPage } from './ServicesPage.tsx';
import { UpdatesPage } from './UpdatesPage.tsx';
import { UsersPage } from './UsersPage.tsx';
import { UpdatesValue } from './values.tsx';

const page = (id: string, title: string, icon: AreaDef['icon'], order: number, Page: AreaDef['Page'], more: Partial<AreaDef> = {}): AreaDef =>
  ({ id, tab: 'settings', group: 'system', title, icon, order, Page, ...more });

/** The pages under System. */
const areas: AreaDef[] = [
  page('power', 'Power', IconPower, 400, PowerPage, { quick: QUICK }),
  page('processes', 'Processes', IconList, 410, ProcessesPage, { search: [{ label: 'Processes', words: 'task manager kill end program', path: ['settings', 'processes'] }] }),
  page('services', 'Services', IconSettingsCog, 420, ServicesPage),
  page('containers', 'Containers', IconBox, 430, ContainersPage, { needs: ['docker'] }),
  page('logs', 'Logs', IconFileText, 440, LogsPage),
  page('updates', 'Updates', IconRefresh, 450, UpdatesPage, { Value: UpdatesValue }),
  page('users', 'Users', IconUsers, 460, UsersPage),
];
export default areas;
