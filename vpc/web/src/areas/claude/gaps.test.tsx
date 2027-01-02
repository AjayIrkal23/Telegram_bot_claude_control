/** What a check found between the cases of the other files: values from before, jobs that the PC has forgotten, a wait that he does not watch. */
import { act } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { VpcError, type Job } from '../../core/index.ts';
import { Topics } from '../../core/net/topics.ts';
import { holds } from '../../core/state/hold.ts';
import { go } from '../../core/state/nav.ts';
import { FakeLink } from '../../core/testing/fakeLink.ts';
import { sayYes } from '../../core/testing.tsx';
import { answered, button, clean, detail, GO, LINK, open, openJob, page, place, press, project, reads, seen, type } from './testing.ts';

clean();
afterEach(() => { vi.restoreAllMocks(); });
const URL_ = 'https://claude.com/cai/oauth/authorize?code=true&state=s1';
const CODE_ = 'aCode-0123456789abcdef#state-0123456789';
const FIELD = 'Enter the code that the page shows';
const never = () => new Promise(() => {});
const to = (...rest: string[]) => act(async () => { go(['mercy', 'settings', 'claude', ...rest]); });
const later = <T,>() => { let end = (_: T) => {}; const promise = new Promise<T>((done) => { end = done; }); return { promise, end: (value: T) => act(async () => { end(value); }) }; };
const reloaded = () => sessionStorage.setItem('vpc-claude-login:mercy', '{"step":"code","email":"x@y.de"}');

it('speaks of the unlock only when the PC answers', async () => {
  const { link } = open(undefined, { unlocked: false });
  const asks = () => page().includes('Unlock to see your projects and sessions.') || page().includes('Locked');
  await vi.waitFor(() => expect(asks()).toBe(true));
  await act(async () => { link.set({ state: 'connecting' }); });
  expect(asks()).toBe(false);
  await act(async () => { link.set({ state: 'offline' }); });
  expect(asks()).toBe(false);
  expect(page()).toContain('mercy does not answer.');
});

describe('a session', () => {
  it('that runs again under the key of one that has ended opens, and does not throw him back to the list', async () => {
    // The real topics: they keep the last value of what nobody looks at any more, and the key of a session is made of its folder.
    const real = new Topics();
    let id = 0;
    real.connected({ sub: () => Promise.resolve(), unsub: () => {}, nextId: () => (id += 1) });
    const given = FakeLink.prototype.topic;
    vi.spyOn(FakeLink.prototype, 'topic').mockImplementation(function topic(this: FakeLink, name, args) {
      return name === 'claude_session' ? real.use(name, args) : given.call(this, name, args);
    });
    open('session:aaaaaaaaaa', { topics: { claude: { rows: [GO] } } });
    await act(async () => { real.event(id, { gone: true }); });
    expect(place()).toBe('');
    await act(() => new Promise((done) => { setTimeout(done, 450); }));     // the subscription has ended
    await to('session:aaaaaaaaaa');
    expect(place()).toBe('session:aaaaaaaaaa');
    await act(async () => { real.event(id, detail()); });
    expect(await reads('Running since 09:12.')).toBeTruthy();
  });

  it('is asked for anew at once when an ended one was cleared, and when a job was over before the page saw it run', async () => {
    const asked = vi.spyOn(FakeLink.prototype, 'topic');
    const it = open(undefined, { topics: { claude: { rows: [{ ...GO, dead: true, url: null }] } } });
    await reads('ended');
    const ways = () => new Set(asked.mock.calls.filter(([topic]) => topic === 'claude').map(([, args]) => JSON.stringify(args))).size;
    const before = ways();
    await press('Clear');
    await vi.waitFor(() => expect(ways()).toBe(before + 1));
    await it.jobs(openJob('done', { state: 'running', reused: true }));
    expect(ways()).toBe(before + 2);
  });
});

describe('a project', () => {
  const now = () => Date.now() / 1000;

  it('does not say that it starts Claude when the session was stopped in the chat since', async () => {
    const it = open('project:GO_UDP');
    await press('New session');
    await it.tell('claude_session', detail());
    await it.tell('claude', { rows: [GO] });
    await it.jobs(openJob('done', { state: 'running', key: GO.key, url: LINK }));
    await reads('Running.');
    await it.tell('claude', { rows: [] });
    expect(button('New session')).toBeTruthy();
    await it.tell('claude', undefined);                 // he comes back to the app, and the list is asked anew
    expect(seen().queryByText('Starting Claude in GO_UDP…')).toBeNull();
    expect(button('New session')).toBeTruthy();
  });

  it('keeps its buttons while it looks again for the link of a session that runs already', async () => {
    const runs = { ...GO, url: null, since: now() - 9000 };
    const it = open('project:GO_UDP', { topics: { claude: { rows: [runs] }, claude_session: { ...detail(), ...runs } } });
    await vi.waitFor(() => expect(button('Look again')).toBeTruthy());
    await press('Look again');
    await it.jobs(openJob('running', {}, { started: Math.floor(now()) }));
    expect(seen().queryByText('Starting Claude in GO_UDP…')).toBeNull();
    expect(button('Stop')!.disabled).toBe(false);
    expect(button('Look again')!.getAttribute('aria-busy')).toBe('true');
    await press('Look again');
    expect(it.ran('claude.open')).toHaveLength(1);
  });

  it('says why nothing can be started when the PC cannot say what runs', async () => {
    open('project:GO_UDP', { topics: { claude: new VpcError('failed', 'tmux does not answer') } });
    await reads(GO.folder);
    expect(seen().getByText('tmux does not answer')).toBeTruthy();
    expect([button('New session')!.disabled, button(/count the people/)]).toEqual([true, null]);
  });

  it('never shows the session of another folder with the same name, also not until it knows its own', async () => {
    const come = later<object>();
    open('project:GO_UDP', { topics: { claude: { rows: [{ ...GO, folder: '/home/x/Documents/GO_UDP' }] }, claude_session: detail() },
      acts: { 'claude.projects': { root: '/r and /home/x/Documents', names: ['GO_UDP', 'Documents/GO_UDP'] }, 'claude.project': () => come.promise } });
    await vi.waitFor(() => expect(seen().getByRole('heading', { name: 'GO_UDP' })).toBeTruthy());
    expect([button('Stop'), button('New session')]).toEqual([null, null]);
    await come.end(project({ folder: '/r/GO_UDP' }));
    expect(button('Stop')).toBeNull();
    expect(button('New session')).toBeTruthy();
  });
});

describe('a Claude login', () => {
  const toCode = async () => {
    await press('Another account');
    await type('Email of the account', 'x@y.de');
    await press('Next');
    await sayYes();
    await answered();
    await reads('Open the sign-in page');
  };
  const older = (state: Job['state'], rows: Job['rows']): Job => openJob(state, {}, { id: 'j7', kind: 'claude.stop_older', rows });
  const loggedIn = async () => {
    const it = open('claude', { acts: { 'claude.login': { url: URL_ }, 'claude.login_code': { result: 'ok', screen: '', at: 1_766_000_000, running: 2 }, 'claude.stop_older': { job: 'j7' } } });
    await toCode();
    await type(FIELD, CODE_);
    await press('Log in');
    await press('Stop them');
    await sayYes();
    await answered();
    return it;
  };

  it('does not offer to stop the old sessions again when the PC has forgotten how many it stopped', async () => {
    const it = await loggedIn();
    await it.jobs(older('done', []));                   // only the last three jobs keep their rows
    expect(button('Stop them')).toBeNull();
    expect(page()).not.toContain('still use the old account');
  });

  it('does not say for ever that it stops them when the PC knows nothing of it', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await loggedIn();
    expect(seen().getByText('Stopping… it can take a minute.')).toBeTruthy();
    await act(async () => { await vi.advanceTimersByTimeAsync(5100); });
    expect(button('Stop them')).toBeTruthy();
  });

  it('gets one new page, also when he looks elsewhere meanwhile, and takes no code until it is there', async () => {
    const come = later<{ url: string }>();
    reloaded();
    const it = open('claude', { acts: { 'claude.login': () => come.promise } });
    await reads('The sign-in page that you have opened is still good.');
    await press('Get a new page');
    await sayYes();
    await answered();
    await to();
    await to('claude');
    expect(await reads('Getting the sign-in page…')).toBeTruthy();
    expect(button('Get a new page')!.getAttribute('aria-busy')).toBe('true');
    await press('Get a new page');
    await type(FIELD, CODE_);
    expect(button('Log in')!.disabled).toBe(true);
    expect(button('Cancel')!.disabled).toBe(false);
    await come.end({ url: URL_ });
    expect(await reads('Open the sign-in page')).toBeTruthy();
    expect(button('Log in')!.disabled).toBe(false);
    expect(it.ran('claude.login')).toHaveLength(1);
  });

  it('offers the new page again when his question for it did not reach the PC', async () => {
    reloaded();
    open('claude', { acts: { 'claude.login': () => { throw new VpcError('offline', 'mercy is not connected.'); } } });
    await press('Get a new page');
    await sayYes();
    await answered();
    expect(await reads('The sign-in page that you have opened is still good.')).toBeTruthy();
    expect(button('Get a new page')!.getAttribute('aria-busy')).toBeNull();
    expect(button('Get a new page')!.disabled).toBe(false);
  });

  it('does not call the old page good when the PC gave no new one: it has ended the login before', async () => {
    reloaded();
    open('claude', { acts: { 'claude.login': () => { throw new VpcError('failed', 'Claude gave no sign-in page.', { screen: 'no network' }); } } });
    await press('Get a new page');
    await sayYes();
    await answered();
    expect(await reads('no network')).toBeTruthy();
    expect(page()).not.toContain('is still good');
    expect((seen().getByLabelText('Email of the account') as HTMLInputElement).value).toBe('x@y.de');
  });

  it('holds the page while the PC checks a code, also after a reload', async () => {
    reloaded();
    open('claude', { acts: { 'claude.login_code': never } });
    await reads('The sign-in page that you have opened is still good.');
    const before = holds.get();
    await type(FIELD, CODE_);
    await press('Log in');
    expect(holds.get()).toBe(before + 1);
  });

  it('says that something is wrong only while it stands there', async () => {
    open('claude', { acts: { 'claude.login': { url: URL_ } } });
    await press('Another account');
    await type('Email of the account', 'nobody');
    await press('Next');
    await reads('That is not an email address.');
    await type('Email of the account', 'x@y.de');
    expect(page()).not.toContain('That is not an email address.');
    await press('Next');
    await sayYes();
    await answered();
    await type(FIELD, 'short');
    await press('Log in');
    await reads('That is not the code from the page.');
    await type(FIELD, CODE_);
    expect(page()).not.toContain('That is not the code from the page.');
  });

  it('keeps what stands in the field when there is nothing to paste, and says so', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: { readText: async () => ' ' }, configurable: true });
    open('claude', { acts: { 'claude.login': { url: URL_ } } });
    await toCode();
    await type(FIELD, CODE_);
    await press('Paste');
    expect((seen().getByLabelText(FIELD) as HTMLInputElement).value).toBe(CODE_);
    expect(page()).toContain('Paste the code into the field.');
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
  });
});
