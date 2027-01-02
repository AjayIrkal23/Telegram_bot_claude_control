import { act, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { go } from '../../core/state/nav.ts';
import { forgetLogins, isCode, isEmail } from './lib/login.ts';
import { answered, button, clean, kept, open, openJob, opened, page, press, reads, seen, type } from './testing.ts';
import type { CodeAnswer } from './types/claude.ts';
import { askedText, sayYes } from '../../core/testing.tsx';

clean();
const URL_ = 'https://claude.com/cai/oauth/authorize?code=true&state=s1';
const CODE_ = 'aCode-0123456789abcdef#state-0123456789';
const answer = (over: Partial<CodeAnswer>): CodeAnswer => ({ result: 'ok', screen: '', at: 1_766_000_000, running: 0, ...over });
const FIELD = 'Enter the code that the page shows';

/** From the page of the login to the field for the code. */
async function toCode(email = 'x@y.de') {
  await press('Another account');
  await type('Email of the account', email);
  await press('Next');
  await sayYes();
  await answered();
  await reads('Open the sign-in page');
}

describe('the Claude login', () => {
  it('goes from the address to "Logged in.", and stops what still has the old account', async () => {
    let who = 'ajay@example.com (Max)';
    const it = open('claude', { acts: { 'claude.account': () => ({ claude: who, github: '' }), 'claude.login': { url: URL_ }, 'claude.login_code': () => { who = 'x@y.de (Pro)'; return answer({ running: 3 }); }, 'claude.stop_older': { job: 'j7' } } });
    expect(await reads('ajay@example.com (Max)')).toBeTruthy();
    await press('Another account');
    await type('Email of the account', 'x at y.de');
    await press('Next');
    expect(seen().getByRole('alert').textContent).toBe('That is not an email address.');
    await type('Email of the account', ' x@y.de ');
    await press('Next');
    expect(await askedText()).toBe('Log mercy in to another Claude account? The present login stays until the new one works.');
    expect(it.ran('claude.login')).toEqual([]);
    await sayYes();
    await answered();
    expect(it.ran('claude.login')).toEqual([{ email: 'x@y.de' }]);
    await press('Open the sign-in page');
    expect(opened).toHaveBeenCalledWith(URL_, '_blank', 'noopener');

    await type(FIELD, 'GO_UDP');
    await press('Log in');
    expect(seen().getByRole('alert').textContent).toBe('That is not the code from the page.');
    expect(it.ran('claude.login_code')).toEqual([]);
    await type(FIELD, ` ${CODE_}\n`);
    await press('Log in');
    expect(it.ran('claude.login_code')).toEqual([{ text: CODE_ }]);
    expect(await reads('Logged in.')).toBeTruthy();
    expect(await reads('x@y.de (Pro)')).toBeTruthy();
    expect(kept()).not.toMatch(/aCode|state|oauth/);

    expect(seen().getByText('3 sessions still use the old account.')).toBeTruthy();
    await press('Stop them');
    expect(await askedText()).toBe('Stop the sessions on mercy that still use the old account? Their chats end.');
    await sayYes();
    await answered();
    expect(it.ran('claude.stop_older')).toEqual([{ before: 1_766_000_000 }]);
    const older = { id: 'j7', kind: 'claude.stop_older' };
    await it.jobs({ ...openJob('running', {}, older), rows: [] });
    expect(seen().getByText('Stopping… it can take a minute.')).toBeTruthy();
    await it.jobs({ ...openJob('done', {}, older), rows: [{ stopped: 1 }] });
    expect(seen().getByText(/^1 session stopped\./)).toBeTruthy();
    await press('Done');
    expect(button('Another account')).toBeTruthy();
  });

  it('says on a shared PC that everybody works with it, in the question too', async () => {
    open('claude', { pc: 'girni' });
    expect(await reads('Everybody who works on girni with this login uses these accounts.')).toBeTruthy();
    await press('Another account');
    await type('Email of the account', 'x@y.de');
    await press('Next');
    expect(await reads(/Everybody who uses Claude on girni then works with it\./)).toBeTruthy();
    await press('Cancel');
    await answered();
    expect(seen().getByLabelText('Email of the account')).toBeTruthy();
    expect(seen().queryByRole('alert')).toBeNull();
  });

  it('asks for the code once more, and says when it did not work or is over', async () => {
    let result: CodeAnswer = answer({ result: 'pending' });
    open('claude', { acts: { 'claude.login': { url: URL_ }, 'claude.login_code': () => result } });
    await toCode();
    await type(FIELD, CODE_);
    await press('Log in');
    expect(await reads('Claude is still busy with it. Send the code again.')).toBeTruthy();
    result = answer({ result: 'failed', screen: 'OAuth error: invalid code' });
    await press('Log in');
    expect(await reads('That did not work. Nothing was changed.')).toBeTruthy();
    expect(seen().getByText('OAuth error: invalid code')).toBeTruthy();
    await press('Start again');
    expect((seen().getByLabelText('Email of the account') as HTMLInputElement).value).toBe('x@y.de');
    result = answer({ result: 'gone' });
    await press('Next');
    await sayYes();
    await answered();
    await type(FIELD, CODE_);
    await press('Log in');
    // `gone` is also what comes after an hour or a restart of the PC: the app cannot tell which, as the chat cannot.
    expect(await reads('This login is over: it has ended, or a newer one took its place.')).toBeTruthy();
    await press('Cancel');
    expect(button('Another account')).toBeTruthy();
  });

  it('says "Logged in." when the login is over because it has worked meanwhile', async () => {
    let who = 'ajay@example.com (Max)';
    let result: CodeAnswer = answer({ result: 'pending' });
    open('claude', { acts: { 'claude.account': () => ({ claude: who, github: '' }), 'claude.login': { url: URL_ }, 'claude.login_code': () => result } });
    await toCode('X@y.de');
    await type(FIELD, CODE_);
    await press('Log in');
    await reads('Claude is still busy with it. Send the code again.');
    who = 'x@y.de (Pro)';                                       // Claude has finished by itself
    result = answer({ result: 'gone', running: 2 });
    await press('Log in');
    expect(await reads('Logged in.')).toBeTruthy();
    expect(button('Done')).toBeTruthy();
    expect(page()).not.toContain('is over');
    expect(button(/^Stop/)).toBeNull();                         // as in the chat: what began since then has the new account
  });

  it('keeps the step and the address over a reload, never the link or the code', async () => {
    const first = open('claude', { acts: { 'claude.login': { url: URL_ } } });
    await toCode();
    await type(FIELD, CODE_);
    expect(JSON.parse(sessionStorage.getItem('vpc-claude-login:mercy')!)).toEqual({ step: 'code', email: 'x@y.de' });
    expect(kept()).not.toMatch(/aCode|state|oauth/);
    first.unmount();
    forgetLogins();
    const again = open('claude', { acts: { 'claude.login': { url: URL_ }, 'claude.login_code': answer({}) } });
    expect((await waitFor(() => seen().getByLabelText(FIELD)) as HTMLInputElement).value).toBe('');
    expect(seen().getByText('x@y.de')).toBeTruthy();
    expect(button('Open the sign-in page')).toBeNull();
    await press('Get a new page');
    await sayYes();
    await answered();
    expect(again.ran('claude.login')).toEqual([{ email: 'x@y.de' }]);
    expect(await reads('Open the sign-in page')).toBeTruthy();
    await press('Cancel');
    expect(sessionStorage.length).toBe(0);
  });

  it('goes on while he looks at another page, and says what is on the way', async () => {
    let come = (_: object) => {};
    open('claude', { acts: { 'claude.login': () => new Promise((done) => { come = done; }) } });
    await press('Another account');
    await type('Email of the account', 'x@y.de');
    await press('Next');
    await sayYes();
    await answered();
    expect(seen().getByText('Getting the sign-in page…')).toBeTruthy();
    await act(async () => { go(['mercy', 'settings', 'claude']); });
    await act(async () => { go(['mercy', 'settings', 'claude', 'claude']); });
    expect(seen().getByText('Getting the sign-in page…')).toBeTruthy();
    await act(async () => { go(['mercy', 'settings', 'claude']); });
    await act(async () => { come({ url: URL_ }); });
    await act(async () => { go(['mercy', 'settings', 'claude', 'claude']); });
    expect(button('Open the sign-in page')).toBeTruthy();
  });

  it('shows what Claude shows when no page comes', async () => {
    open('claude', { acts: { 'claude.login': () => { throw new VpcError('failed', 'Claude gave no sign-in page.', { screen: 'Error: no network' }); } } });
    await press('Another account');
    await type('Email of the account', 'x@y.de');
    await press('Next');
    await sayYes();
    await answered();
    expect(await reads('Claude gave no sign-in page.')).toBeTruthy();
    expect(seen().getByText('Error: no network')).toBeTruthy();
    expect(button('Next')!.disabled).toBe(false);
    // The step says it, so no short message says it a second time.
    expect(screen.getAllByText('Claude gave no sign-in page.')).toHaveLength(1);
  });

  it.each([['away', 'by a short message'], ['away and back', 'on its step alone']])('tells him of a refusal that comes while he is %s %s', async (where) => {
    let refuse = (_: Error) => {};
    open('claude', { acts: { 'claude.login': () => new Promise((_, no) => { refuse = no; }) } });
    await press('Another account');
    await type('Email of the account', 'x@y.de');
    await press('Next');
    await sayYes();
    await answered();
    await act(async () => { go(['mercy', 'settings', 'claude']); });
    if (where === 'away and back') await act(async () => { go(['mercy', 'settings', 'claude', 'claude']); });
    await act(async () => { refuse(new VpcError('failed', 'Claude gave no sign-in page.')); });
    expect(screen.getAllByText('Claude gave no sign-in page.')).toHaveLength(1);
    expect(screen.queryByRole('alert') !== null).toBe(where === 'away and back');
  });

  it('pastes the code where the browser allows it', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: { readText: async () => ` ${CODE_} ` }, configurable: true });
    open('claude', { acts: { 'claude.login': { url: URL_ } } });
    await toCode();
    await press('Paste');
    expect((seen().getByLabelText(FIELD) as HTMLInputElement).value).toBe(CODE_);
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
  });

  it('pastes nothing over a code that is being checked', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: { readText: async () => CODE_ }, configurable: true });
    open('claude', { acts: { 'claude.login': { url: URL_ }, 'claude.login_code': () => new Promise(() => {}) } });
    await toCode();
    await type(FIELD, CODE_);
    await press('Log in');
    expect(button('Paste')!.disabled).toBe(true);
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
  });

  it('has a button to log in when nobody is', async () => {
    open('claude', { acts: { 'claude.account': { claude: null, github: '' } } });
    expect(await reads('Nobody is logged in.')).toBeTruthy();
    expect(button('Log in')).toBeTruthy();
  });

  it('knows the forms of the PC', () => {
    expect(['a@b.c', 'new+x@example.com', 'a@b', 'a b@c.de', '', 'x@y.de\n'].map(isEmail)).toEqual([true, true, false, false, false, false]);
    expect([CODE_, 'short#x', 'a-code-without-its-second-part', `a b${CODE_}`, `${'a'.repeat(1024)}#x`].map(isCode)).toEqual([true, false, false, false, false]);
  });
});
