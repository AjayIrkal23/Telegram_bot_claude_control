// What the pages of Claude say while something is wrong, asked or on its way.
import { act } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { askedText, sayYes } from '../../core/testing.tsx';
import { button, clean, open, page, press, reads, seen, type } from './testing.ts';

clean();
const never = () => new Promise(() => {});
const busy = () => button('Try again')!.getAttribute('aria-busy');

describe('"Try again"', () => {
  it('works until the list of sessions has answered, also with the same answer', async () => {
    const wrong = new VpcError('failed', 'tmux on mercy does not answer.');
    let asked = false;
    const view = open('project:GO_UDP', { topics: { claude: () => (asked ? undefined : wrong) } });
    await reads(wrong.msg);
    asked = true;
    await press('Try again');
    expect(busy()).toBe('true');
    await view.tell('claude', wrong);
    await vi.waitFor(() => expect(busy()).toBeNull());
    expect(seen().getByText(wrong.msg)).toBeTruthy();
  });

  it('works until a question that failed is answered', async () => {
    let [asks, end] = [0, (_answer: unknown) => {}];
    open('github', { acts: { 'claude.account': () => {
      if ((asks += 1) === 1) throw new VpcError('timeout', 'GitHub did not answer within 20 s.');
      return new Promise((done) => { end = done; });
    } } });
    await reads('GitHub did not answer within 20 s.');
    await press('Try again');
    expect(busy()).toBe('true');
    await act(async () => { end({ claude: null, github: 'ajay' }); });
    await reads('ajay');
  });
});

describe('the pages say', () => {
  it('which folder of projects could not be read', async () => {
    open(undefined, { acts: { 'claude.projects': () => { throw new VpcError('failed', 'mercy could not read the folders of your projects.', { folder: '/mnt/nas/code' }); } } });
    await reads('mercy could not read the folders of your projects.');
    expect(seen().getByText('/mnt/nas/code')).toBeTruthy();
    expect(button('Try again')).toBeTruthy();
  });

  it('on the GitHub login since when the PC does not answer, with "Try now"', async () => {
    const view = open('github');
    await reads('AjayIrkal23');
    await act(async () => { view.link.set({ state: 'offline', lastSeen: Date.now() }); });
    await reads(/mercy does not answer since/);
    expect(button('Try now')).toBeTruthy();
  });

  it('since when also on the locked page', async () => {
    const { link } = open(undefined, { unlocked: false });
    await act(async () => { link.set({ state: 'offline', lastSeen: Date.now() }); });
    await vi.waitFor(() => expect(page()).toContain('mercy does not answer since'));
  });

  it('nothing of a sign-in page while the question for it is open', async () => {
    open('claude', { acts: { 'claude.login': never } });
    await press('Another account');
    await type('Email of the account', 'x@y.de');
    await press('Next');
    await askedText();
    expect(page()).not.toContain('Getting the sign-in page…');
    await sayYes();
    await vi.waitFor(() => expect(page()).toContain('Getting the sign-in page…'));
  });

  it('no turning GitHub button while the question for it is open', async () => {
    open('github', { acts: { 'github.login': never } });
    await reads('AjayIrkal23');
    const key = button('Log in anew')!;                     // behind the question, what is seen is the question
    await press('Log in anew');
    await askedText();
    expect(key.getAttribute('aria-busy')).toBeNull();
    await sayYes();
    await vi.waitFor(() => expect(key.getAttribute('aria-busy')).toBe('true'));
  });

  it('no more that GitHub did not answer once there is a code', async () => {
    open('github', { acts: { 'claude.account': { claude: null, github: null }, 'github.login': { code: 'AB12-CD34', url: 'https://github.com/login/device' }, 'github.result': never } });
    await reads('GitHub did not answer.');
    await press('Log in');
    await sayYes();
    await reads('AB12-CD34');
    expect(page()).not.toContain('GitHub did not answer.');
  });
});
