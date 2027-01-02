/** What comes late, or after he has looked away: answers of the PC that must not undo what he did meanwhile, and the ends that he misses. */
import { act, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { sayYes } from '../../core/testing.tsx';
import { holds } from '../../core/state/hold.ts';
import { go } from '../../core/state/nav.ts';
import { answered, button, clean, detail, GO, LINK, open, openJob, page, press, reads, seen, stopJob, type } from './testing.ts';

clean();
const URL_ = 'https://claude.com/cai/oauth/authorize?code=true&state=s1';
const CODE_ = 'aCode-0123456789abcdef#state-0123456789';
const FIELD = 'Enter the code that the page shows';
const running = { claude: { rows: [GO] }, claude_session: detail() };
const later = <T,>() => { let end = (_: T) => {}; const promise = new Promise<T>((done) => { end = done; }); return { promise, end: (value: T) => act(async () => { end(value); }) }; };

async function address() {
  await press('Another account');
  await type('Email of the account', 'x@y.de');
  await press('Next');
  await sayYes();
  await answered();
}

describe('a Claude login', () => {
  it('that he cancels while the sign-in page is on its way stays cancelled', async () => {
    const come = later<{ url: string }>();
    open('claude', { acts: { 'claude.login': () => come.promise } });
    await address();
    await press('Cancel');
    await come.end({ url: URL_ });
    expect(button('Open the sign-in page')).toBeNull();
    expect(button('Another account')).toBeTruthy();
    expect(sessionStorage.length).toBe(0);
  });

  it('that he cancels while a new page is on its way stays cancelled', async () => {
    const come = later<{ url: string }>();
    sessionStorage.setItem('vpc-claude-login:mercy', '{"step":"code","email":"x@y.de"}');
    open('claude', { acts: { 'claude.login': () => come.promise } });
    await reads('The sign-in page that you have opened is still good.');
    await press('Get a new page');
    await sayYes();
    await answered();
    await press('Cancel');
    await come.end({ url: URL_ });
    expect(button('Open the sign-in page')).toBeNull();
    expect(button('Another account')).toBeTruthy();
  });

  it('keeps saying that the code is checked while he looks elsewhere, and offers no second try and no Cancel', async () => {
    const come = later<object>();
    const it = open('claude', { acts: { 'claude.login': { url: URL_ }, 'claude.login_code': () => come.promise } });
    await address();
    await type(FIELD, CODE_);
    await press('Log in');
    expect(button('Cancel')!.disabled).toBe(true);
    await act(async () => { go(['mercy', 'settings', 'claude']); });
    await act(async () => { go(['mercy', 'settings', 'claude', 'claude']); });
    expect(seen().getByText('Checking the code…')).toBeTruthy();
    expect(button('Cancel')!.disabled).toBe(true);
    await type(FIELD, CODE_);
    await press('Log in');
    expect(it.ran('claude.login_code')).toHaveLength(1);
    await come.end({ result: 'ok', screen: '', at: 1_766_000_000, running: 0 });
    expect(await reads('Logged in.')).toBeTruthy();
  });

  it('offers no new page while the code for the present one is checked', async () => {
    sessionStorage.setItem('vpc-claude-login:mercy', '{"step":"code","email":"x@y.de"}');
    open('claude', { acts: { 'claude.login_code': () => new Promise(() => {}) } });
    await reads('The sign-in page that you have opened is still good.');
    await type(FIELD, CODE_);
    expect(button('Get a new page')!.disabled).toBe(false);
    await press('Log in');
    expect(button('Get a new page')!.disabled).toBe(true);
  });

  it('frees the field again when the PC could not take the code', async () => {
    open('claude', { acts: { 'claude.login': { url: URL_ }, 'claude.login_code': () => { throw new VpcError('failed', 'Claude did not take the code.'); } } });
    await address();
    await type(FIELD, CODE_);
    await press('Log in');
    expect(button('Cancel')!.disabled).toBe(false);
    expect(button('Log in')!.disabled).toBe(false);
  });

  it('holds the page while the link of the sign-in page would be lost by a reload', async () => {
    open('claude', { acts: { 'claude.login': { url: URL_ } } });
    await reads('Another account');
    const before = holds.get();
    await address();
    await reads('Open the sign-in page');
    expect(holds.get()).toBe(before + 1);
    await press('Cancel');
    expect(holds.get()).toBe(before);
  });

  it('shows how the stop of the old sessions ended also after he has looked elsewhere', async () => {
    const it = open('claude', { acts: { 'claude.login': { url: URL_ }, 'claude.login_code': { result: 'ok', screen: '', at: 1_766_000_000, running: 2 }, 'claude.stop_older': { job: 'j7' } } });
    await address();
    await type(FIELD, CODE_);
    await press('Log in');
    await press('Stop them');
    await sayYes();
    await answered();
    await act(async () => { go(['mercy', 'settings', 'claude']); });
    await it.jobs({ ...openJob('done', {}, { id: 'j7', kind: 'claude.stop_older' }), rows: [{ stopped: 2 }] });
    await act(async () => { go(['mercy', 'settings', 'claude', 'claude']); });
    expect(seen().getByText(/^2 sessions stopped\./)).toBeTruthy();
    expect(button('Stop them')).toBeNull();
  });
});

it('holds the page while the one-time code of GitHub is on view', async () => {
  open('github', { acts: { 'github.login': { code: 'AB12-CD34', url: 'https://github.com/login/device' }, 'github.result': () => new Promise(() => {}) } });
  await reads('AjayIrkal23');
  const before = holds.get();
  await press('Log in anew');
  await sayYes();
  await answered();
  await reads('AB12-CD34');
  expect(holds.get()).toBe(before + 1);
  await act(async () => { go(['mercy', 'settings', 'claude']); });
  expect(holds.get()).toBe(before);
});

describe('a GitHub login', () => {
  it('is not asked for a second time when he looks elsewhere while the code is on its way', async () => {
    const come = later<{ code: string; url: string }>();
    const it = open('github', { acts: { 'github.login': () => come.promise, 'github.result': () => new Promise(() => {}) } });
    await reads('AjayIrkal23');
    await press('Log in anew');
    await sayYes();
    await answered();
    await act(async () => { go(['mercy', 'settings', 'claude']); });
    await act(async () => { go(['mercy', 'settings', 'claude', 'github']); });
    expect(button('Log in anew')!.getAttribute('aria-busy')).toBe('true');
    await press('Log in anew');
    await come.end({ code: 'AB12-CD34', url: 'https://github.com/login/device' });
    expect(it.ran('github.login')).toHaveLength(1);
    expect(await reads('AB12-CD34')).toBeTruthy();
  });
});

describe('a project', () => {
  it('says what is wrong when the PC cannot read the session, in place of loading for ever', async () => {
    open('project:GO_UDP', { topics: { claude: { rows: [GO] }, claude_session: new VpcError('failed', 'tmux does not answer') } });
    expect(await reads('tmux does not answer')).toBeTruthy();
  });

  it('does not say that it starts Claude right after he has stopped it', async () => {
    const it = open('project:GO_UDP');
    await press('New session');
    const started = openJob('done', { state: 'running', key: GO.key, url: LINK });
    await it.tell('claude_session', detail());
    await it.tell('claude', { rows: [GO] });
    await it.jobs(started);
    await it.jobs(stopJob('running'), started);
    await it.tell('claude', { rows: [] });
    await it.jobs(stopJob('done'), started);
    await it.tell('claude', undefined);                 // asked anew, and no answer yet
    expect(seen().queryByText('Starting Claude in GO_UDP…')).toBeNull();
    expect(button('New session')).toBeTruthy();
  });

  it('still bridges the moment between a start that has ended and the list', async () => {
    const it = open('project:GO_UDP');
    await press('New session');
    await it.tell('claude', undefined);
    await it.jobs(openJob('done', { state: 'running', key: GO.key, url: LINK }), stopJob('done'));      // that stop was before this start
    expect(seen().getByText('Starting Claude in GO_UDP…')).toBeTruthy();
  });

  it('reads the past chats again when the session that ran there has ended', async () => {
    const it = open('project:GO_UDP', { topics: running });
    await reads('Running since 09:12.');
    expect(it.ran('claude.project')).toHaveLength(1);
    await it.tell('claude', { rows: [] });
    await vi.waitFor(() => expect(it.ran('claude.project')).toHaveLength(2));
  });

  it('reads the past chats again when the one that he wants has gone', async () => {
    const it = open('project:GO_UDP', { acts: { 'claude.open': () => { throw new VpcError('not_found', 'That chat is not there any more.'); } } });
    await press(/count the people/);
    await vi.waitFor(() => expect(it.ran('claude.project')).toHaveLength(2));
    expect(page()).toContain('That chat is not there any more.');
  });
});

describe('the list', () => {
  it('counts one folder as one', async () => {
    open(undefined, { acts: { 'claude.projects': { root: '/x', names: ['one'] } } });
    expect(await reads('1 folder')).toBeTruthy();
  });

  it('offers no unlock while the PC does not answer', async () => {
    const { link } = open(undefined, { unlocked: false });
    await vi.waitFor(() => expect(page()).toContain('Unlock to see your projects and sessions.'));
    const offered = () => [...document.querySelectorAll('button')].filter((one) => !one.closest('dialog') && one.textContent === 'Unlock mercy').length;
    expect(offered()).toBeGreaterThan(0);
    await act(async () => { link.set({ state: 'offline' }); });
    expect(offered()).toBe(0);
  });

  it('says whose accounts these are above both logins on a shared PC', async () => {
    open(undefined, { pc: 'girni' });
    await reads('Running');
    const logins = within(await vi.waitFor(() => seen().getByRole('region', { name: 'Logins' })));
    const note = logins.getByText('Everybody who works on girni with this login uses these accounts.');
    const first = await logins.findByRole('button', { name: /^Claude/ });
    expect(note.compareDocumentPosition(first) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

});

describe('a button for what this PC does not have is not drawn', () => {
  const without = ({ link }: ReturnType<typeof open>, gone: string) => act(async () => { link.set({ actions: new Map([...link.get().actions].filter(([id]) => id !== gone)) }); });

  it('Clear', async () => {
    const it = open(undefined, { topics: { claude: { rows: [{ ...GO, dead: true, url: null }] } } });
    await reads('ended');
    expect(button('Clear')).toBeTruthy();
    await without(it, 'claude.clear');
    expect(button('Clear')).toBeNull();
  });

  it('Look again', async () => {
    const it = open('project:GO_UDP', { topics: { claude: { rows: [{ ...GO, url: null }] }, claude_session: { ...detail(), url: null } } });
    await vi.waitFor(() => expect(button('Look again')).toBeTruthy());
    await without(it, 'claude.open');
    expect(button('Look again')).toBeNull();
  });

  it('Stop them', async () => {
    const it = open('claude', { acts: { 'claude.login': { url: URL_ }, 'claude.login_code': { result: 'ok', screen: '', at: 1_766_000_000, running: 2 } } });
    await address();
    await type(FIELD, CODE_);
    await press('Log in');
    expect(button('Stop them')).toBeTruthy();
    await without(it, 'claude.stop_older');
    expect(button('Stop them')).toBeNull();
  });
});
