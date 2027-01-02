import { IconRobot } from '@tabler/icons-react';
import { QuickSwitch, usePc, useSession, useTopic, type AreaDef } from '../../core/index.ts';
import { ClaudePage } from './ClaudePage.tsx';

/** How many sessions run, readable without the unlock; the way to the page. */
function Quick({ where }: { where: 'overview' | 'home' }) {
  const { name } = usePc();
  const { unlocked } = useSession();
  const { data, error } = useTopic<{ claude_sessions: number }>('slow');
  // A dash where nothing is on its way: a locked PC is not asked, or it could not count them.
  const value = data ? `${data.claude_sessions} running` : unlocked && !error ? undefined : '—';
  return <QuickSwitch where={where} icon={IconRobot} label="Claude" value={value} to={[name, 'settings', 'claude']} />;
}

const page = ['settings', 'claude'];
const area: AreaDef = {
  id: 'claude', tab: 'settings', group: 'system', title: 'Claude', icon: IconRobot, order: 390, needs: ['claude'], Page: ClaudePage,
  quick: [{ order: 5, Component: Quick, needs: ['claude'] }],
  search: [
    { label: 'Projects', words: 'claude session chat resume folder code', path: page },
    { label: 'Claude login', words: 'account switch sign in plan', path: [...page, 'claude'] },
    { label: 'GitHub login', words: 'gh git account sign in', path: [...page, 'github'] },
  ],
};
export default area;
