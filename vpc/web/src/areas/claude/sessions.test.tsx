import { act } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { currentPath } from '../../core/state/nav.ts';
import area from './index.tsx';
import { button, clean, detail, GO, LINK, open, openJob, opened, page, place, press, project, reads, seen, stopJob } from './testing.ts';
import { askedText, sayYes } from '../../core/testing.tsx';

clean();
const running = { claude: { rows: [GO] }, claude_session: detail() };

describe('a project', () => {
  it('starts a session, says where it stands with what Claude shows, and gives the link', async () => {
    const it = open('project:GO_UDP');
    expect(await reads(GO.folder)).toBeTruthy();
    await press('New session');
    expect(it.ran('claude.open')).toEqual([{ name: 'GO_UDP' }]);
    expect(seen().getByText('Starting Claude in GO_UDP…')).toBeTruthy();
    expect(button('New session')).toBeNull();
    await it.jobs(openJob('running', {}));
    await it.tell('claude_session', detail({ url: null, tail: 'Trust this folder?' }));
    await it.tell('claude', { rows: [{ ...GO, since: Date.now() / 1000 }] });
    expect(seen().getByText('Trust this folder?')).toBeTruthy();
    expect(button('Stop')).toBeNull();
    await it.tell('claude_session', detail());
    await it.jobs(openJob('done', { state: 'running', key: GO.key, url: LINK, reused: false, tail: '' }));
    expect(seen().getByText('Running.')).toBeTruthy();
    await press('Open in Claude');
    expect(opened).toHaveBeenCalledWith(LINK, '_blank', 'noopener');
    expect(seen().queryByRole('region', { name: 'Past chats' })).toBeNull();
  });

  it('goes on with a past chat, whose title is text', async () => {
    const it = open('project:GO_UDP');
    await press(/<b>bold<\/b>/);
    expect(it.ran('claude.open')).toEqual([{ name: 'GO_UDP', chat: 'chat-2' }]);
    expect(seen().getByText('Resuming a chat in GO_UDP…')).toBeTruthy();
  });

  it('finds a start again that another device or an earlier visit has begun', async () => {
    const it = open('project:GO_UDP', { topics: { jobs: { rows: [openJob('running', { name: 'RLIPL' }, { id: 'j9' }), openJob('running', { chat: 'chat-1' })] } } });
    expect(await reads('Resuming a chat in GO_UDP…')).toBeTruthy();
    expect(button('New session')).toBeNull();
    expect(it.ran('claude.open')).toEqual([]);
  });

  it.each([
    [null, { reused: true }, 'It was running already.'],
    ['chat-1', { reused: true, chat: 'chat-1' }, 'One session at a time in a folder. Stop it first to resume another chat.'],
    ['chat-1', { reused: false, chat: null }, 'One session at a time in a folder. Stop it first to resume another chat.'],
    ['chat-1', { reused: false, chat: 'chat-1' }, 'Running.'],
  ])('says what a start of %s brought when something ran there (%o)', async (chat, row, says) => {
    const it = open('project:GO_UDP');
    await press(chat ? /count the people/ : 'New session');
    await it.tell('claude_session', detail());
    await it.tell('claude', { rows: [GO] });
    await it.jobs(openJob('done', { state: 'running', url: LINK, ...row }));
    expect(seen().getByText(says)).toBeTruthy();
  });

  it('looks again for a link that did not come, in the same way as before', async () => {
    const it = open('project:GO_UDP');
    await press(/count the people/);
    await it.tell('claude_session', detail({ url: null, tail: 'Connecting' }));
    await it.tell('claude', { rows: [GO] });
    await it.jobs(openJob('done', { state: 'running', chat: 'chat-1', url: null, tail: 'Connecting' }));
    expect(seen().getByText('Running, but no link yet.')).toBeTruthy();
    expect(seen().getByText('In the Claude app, open Code › GO_UDP.')).toBeTruthy();
    expect(seen().getByText('Connecting')).toBeTruthy();
    await press('Look again');
    expect(it.ran('claude.open')).toEqual([{ name: 'GO_UDP', chat: 'chat-1' }, { name: 'GO_UDP', chat: 'chat-1' }]);
  });

  it.each([
    [{ state: 'exited' as const, tail: 'Error: not trusted' }, '', 'Claude ended while it was starting.'],
    [{ state: 'stopped' as const, tail: '' }, '', 'It was stopped while it was starting.'],
    [{ tail: '' }, 'Claude on mercy did not answer within 60 s.', 'Claude on mercy did not answer within 60 s.'],
  ])('says why a start failed (%o) and tries again', async (row, line, says) => {
    const it = open('project:GO_UDP');
    await press(/count the people/);
    await it.jobs(openJob('failed', { chat: 'chat-1', ...row }, { line }));
    expect(seen().getByText(says)).toBeTruthy();
    if (row.tail) expect(seen().getByText(row.tail)).toBeTruthy();
    expect(button('New session')).toBeTruthy();
    await press('Try again');
    expect(it.ran('claude.open').at(-1)).toEqual({ name: 'GO_UDP', chat: 'chat-1' });
  });

  it('follows what the chat does there: a session comes, and goes again', async () => {
    const it = open('project:GO_UDP');
    await vi.waitFor(() => expect(button('New session')!.disabled).toBe(false));
    await it.tell('claude_session', detail());
    await it.tell('claude', { rows: [GO] });
    expect(seen().getByText('Running since 09:12.')).toBeTruthy();
    expect(button('New session')).toBeNull();
    await it.tell('claude', { rows: [] });
    expect(button('New session')).toBeTruthy();
    expect(it.ran('claude.open')).toEqual([]);
  });

  it('shows the last lines of one that has ended by itself, and clears it', async () => {
    const it = open('project:GO_UDP', { topics: { claude: { rows: [{ ...GO, dead: true }] }, claude_session: detail({ dead: true, url: null, tail: 'Pane is dead' }) } });
    expect(await reads('Claude has ended here.')).toBeTruthy();
    expect(seen().getByText('Pane is dead')).toBeTruthy();
    expect(button('New session')).toBeTruthy();
    await press('Clear');
    expect(it.ran('claude.clear')).toEqual([{ key: GO.key }]);
  });

  it('does not wait for ever for a start of which the PC knows nothing any more', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    open('project:GO_UDP');
    await press('New session');
    expect(seen().getByText('Starting Claude in GO_UDP…')).toBeTruthy();
    await act(async () => { await vi.advanceTimersByTimeAsync(5100); });
    expect(button('New session')).toBeTruthy();
  });

  it('opens the home folder, the editor, and says when a project is gone', async () => {
    const first = open('project:', { acts: { 'claude.project': project({ label: 'Home folder', folder: '/home/mercy', chats: [] }) } });
    expect(await reads('No past chats here yet.')).toBeTruthy();
    expect(first.ran('claude.project')).toEqual([{ name: '' }]);
    await press('Code');
    expect(currentPath()).toEqual(['mercy', 'files', 'code', '/home/mercy']);
    first.unmount();
    open('project:old', { acts: { 'claude.project': () => { throw new VpcError('not_found', 'There is no such project on mercy any more.'); } } });
    expect(await reads('There is no such project on mercy any more.')).toBeTruthy();
    expect(button('New session')).toBeNull();
  });

  it('has no button to the editor or a terminal while the app has none', async () => {
    open('project:GO_UDP', { areas: [area], topics: running });
    expect(await reads(GO.folder)).toBeTruthy();
    expect(button('Stop')).toBeTruthy();
    expect([button('Code'), button('Open in Terminal')]).toEqual([null, null]);
  });
});

describe('a session', () => {
  it('stops only after a yes, says that it takes time, and goes back to the list', async () => {
    const it = open('session:aaaaaaaaaa', { topics: running });
    expect(await reads('Running since 09:12.')).toBeTruthy();
    await press('Stop');
    expect(await askedText()).toBe('Stop Claude in GO_UDP on mercy? Its chats end, which can take a minute.');
    await press('Cancel');
    expect(it.ran('claude.stop')).toEqual([]);
    await vi.waitFor(() => expect(document.querySelector('dialog[open]')).toBeNull());
    await press('Stop');
    await sayYes();
    expect(it.ran('claude.stop')).toEqual([{ key: GO.key }]);
    await vi.waitFor(() => expect(document.querySelector('dialog[open]')).toBeNull());
    await it.jobs(stopJob('running'));
    expect(seen().getByText('Stopping… it can take a minute.')).toBeTruthy();
    expect(button('Stop')!.disabled).toBe(true);
    await it.tell('claude', { rows: [] });
    await it.jobs(stopJob('done'));
    await it.tell('claude_session', { gone: true });
    expect(place()).toBe('');
    expect(page()).toContain('Stopped.');
  });

  it('that has gone meanwhile says so and shows the list', async () => {
    const it = open('session:aaaaaaaaaa', { topics: running });
    await reads('Running since 09:12.');
    await it.tell('claude_session', { gone: true });
    expect(place()).toBe('');
    expect(page()).toContain('This session has ended.');
  });

  it('opens as a terminal, in the words of the system of the PC', async () => {
    const first = open('session:aaaaaaaaaa', { topics: running });
    await press('Open in Terminal');
    expect(currentPath()).toEqual(['mercy', 'terminal', 'caaaaaaaaaa']);
    first.unmount();
    open('session:aaaaaaaaaa', { topics: running, system: 'windows' });
    await vi.waitFor(() => expect(button('Open in PowerShell')).toBeTruthy());
    expect(page()).not.toMatch(/Terminal|As root|Super/);
  });

  it('keeps what it knew while the PC is away, and offers nothing that would not arrive', async () => {
    const { link } = open('session:aaaaaaaaaa', { topics: running });
    await reads('Running since 09:12.');
    await act(async () => { link.set({ state: 'offline', offlineSince: Date.now() }); });
    expect(seen().getByText(/Ready/)).toBeTruthy();
    expect(button('Stop')!.disabled).toBe(true);
    expect(button('Try now')).toBeTruthy();
    expect(button('Open in Claude')!.disabled).toBe(false);
  });
});
