import { screen, within } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import area from './index.tsx';
import { button, clean, detail, GO, LINK, open, opened, page, place, press, reads, seen, type } from './testing.ts';

clean();

it('shows what runs since when, opens it outside, and clears what has ended', async () => {
  const it = open(undefined, { topics: { claude: { rows: [GO, { key: 'bbbbbbbbbb', label: 'RLIPL', folder: '/x/RLIPL', dead: true }] }, claude_session: detail() } });
  expect(await reads('since 09:12')).toBeTruthy();
  expect(seen().getByText('ended')).toBeTruthy();
  await press('Open in Claude');
  expect(opened).toHaveBeenCalledWith(LINK, '_blank', 'noopener');
  await press('Clear');
  expect(it.ran('claude.clear')).toEqual([{ key: 'bbbbbbbbbb' }]);
  expect(it.ran('claude.stop')).toEqual([]);
  await press(/^GO_UDPsince/);
  expect(place()).toBe('session:aaaaaaaaaa');
});

it('says which folder is meant when two sessions have the same name', async () => {
  open(undefined, { topics: { claude: { rows: [GO, { ...GO, key: 'bbbbbbbbbb', folder: '/other/GO_UDP' }] }, claude_session: detail() } });
  expect(await reads('/other/GO_UDP')).toBeTruthy();
});

it('lists the projects, searches them, and says when none fits', async () => {
  open();
  expect(await reads('3 folders')).toBeTruthy();
  expect(seen().getByText('No session is running.')).toBeTruthy();
  await type('Search a project', 'udp');
  expect(seen().getByText('1 of 3')).toBeTruthy();
  expect(button('RLIPL')).toBeNull();
  expect(seen().queryByRole('region', { name: 'Logins' })).toBeNull();
  await type('Search a project', 'zzz');
  expect(seen().getByText('No folder matches. Try another name.')).toBeTruthy();
  await press('All projects');
  await press('a b');
  expect(place()).toBe('project:a b');
});

it('shows both logins, also when nobody is logged in or GitHub is silent', async () => {
  const first = open();
  const logins = () => within(seen().getByRole('region', { name: 'Logins' }));
  expect(await logins().findByText('ajay@example.com (Max)')).toBeTruthy();
  expect(logins().getByText('AjayIrkal23')).toBeTruthy();
  first.unmount();
  open(undefined, { acts: { 'claude.account': { claude: null, github: null } } });
  expect(await logins().findByText('nobody')).toBeTruthy();
  expect(logins().getByText('did not answer')).toBeTruthy();
  expect(page()).not.toContain('Everybody who works on');
});

it('says on a shared PC whose accounts these are', async () => {
  open(undefined, { pc: 'girni' });
  expect(await reads('Everybody who works on girni with this login uses these accounts.')).toBeTruthy();
});

it('shows its three headings before the unlock and asks the PC nothing', async () => {
  const { link } = open(undefined, { unlocked: false });
  await vi.waitFor(() => expect(page()).toContain('Unlock to see your projects and sessions.'));
  for (const name of ['Running', 'Projects', 'Logins']) expect(screen.getByRole('heading', { level: 2, name, hidden: true })).toBeTruthy();
  expect(link.ran.filter(({ id }) => id.startsWith('claude.'))).toEqual([]);
});

it('shows an error of the PC in its words, with another try', async () => {
  let bad = true;
  const it = open(undefined, {
    acts: { 'claude.projects': () => { if (bad) throw new VpcError('failed', 'No such file or directory'); return { root: '/x', names: [] }; } },
    topics: { claude: new VpcError('failed', 'tmux does not answer') },
  });
  expect(await reads('No such file or directory')).toBeTruthy();
  expect(seen().getByText('tmux does not answer')).toBeTruthy();
  bad = false;
  await press('Try again');
  expect(await reads('No folders yet in /x')).toBeTruthy();
  expect(it.ran('claude.projects')).toHaveLength(2);
});

it('is the first page under System and has a place among the quick switches of Overview, not on Home', () => {
  expect(area).toMatchObject({ id: 'claude', tab: 'settings', group: 'system', needs: ['claude'] });
  expect(area.order).toBeLessThan(400);
  expect(area.quick!.map(({ order, home }) => [order, home])).toEqual([[5, undefined]]);
  expect(area.search!.map(({ label }) => label)).toEqual(['Projects', 'Claude login', 'GitHub login']);
});
