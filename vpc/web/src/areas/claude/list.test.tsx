import { act, screen, within } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { FakeLink } from '../../core/testing/fakeLink.ts';
import area from './index.tsx';
import { button, clean, detail, GO, LINK, open, opened, page, place, press, reads, seen, type } from './testing.ts';

clean();

it('shows what runs since when, opens it outside, and clears what has ended, all from one look at the PC', async () => {
  const asked = vi.spyOn(FakeLink.prototype, 'topic');
  const it = open(undefined, { topics: { claude: { rows: [GO, { ...GO, key: 'bbbbbbbbbb', label: 'RLIPL', folder: '/x/RLIPL', dead: true, url: null }] } } });
  expect(await reads('since 09:12')).toBeTruthy();
  const topics = asked.mock.calls.map(([topic]) => topic);
  expect([topics.includes('claude'), topics.includes('claude_session')]).toEqual([true, false]);
  asked.mockRestore();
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
  open(undefined, { topics: { claude: { rows: [GO, { ...GO, key: 'bbbbbbbbbb', folder: '/other/GO_UDP' }] } } });
  expect(await reads('/other/GO_UDP')).toBeTruthy();
});

it('says that a session is being stopped in the chat, in the list and on its page, and offers no second stop', async () => {
  const it = open('session:aaaaaaaaaa', { topics: { claude: { rows: [GO] }, claude_session: detail() } });
  await reads('Running since 09:12.');
  await it.tell('claude', { rows: [{ ...GO, stopping: true }] });
  expect(seen().getByText('Stopping… it can take a minute.')).toBeTruthy();
  expect(button('Stop')!.disabled).toBe(true);
  it.unmount();
  open(undefined, { topics: { claude: { rows: [{ ...GO, stopping: true }] } } });
  expect(await reads('stopping…')).toBeTruthy();
  expect(button('Open in Claude')).toBeNull();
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
  const part = (name: string) => within(seen().getByRole('region', { name }));
  bad = false;
  await act(async () => { part('Projects').getByRole('button', { name: 'Try again' }).click(); });
  expect(await reads('No folders yet in /x')).toBeTruthy();
  expect(it.ran('claude.projects')).toHaveLength(2);
  // What runs is a topic, which is asked for in other words then: the same ones would bring the same error.
  expect(part('Running').getByText('tmux does not answer')).toBeTruthy();
  const asked = vi.spyOn(it.link, 'topic');
  await act(async () => { part('Running').getByRole('button', { name: 'Try again' }).click(); });
  expect(asked).toHaveBeenCalledWith('claude', { now: expect.stringMatching(/again 1$/) });
});

it('is the first page under System and has a place among the quick switches of Overview, not on Home', () => {
  expect(area).toMatchObject({ id: 'claude', tab: 'settings', group: 'system', needs: ['claude'] });
  expect(area.order).toBeLessThan(400);
  expect(area.quick!.map(({ order, home }) => [order, home])).toEqual([[5, undefined]]);
  expect(area.search!.map(({ label }) => label)).toEqual(['Projects', 'Claude login', 'GitHub login']);
});
