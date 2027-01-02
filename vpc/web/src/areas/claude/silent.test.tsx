// "Try again" after 10 s without an answer. The qa run sees these five as one button of the kit and presses it once, so each is pressed here.
import { act } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { clean, open, press } from './testing.ts';

clean();
const never = () => new Promise(() => {});
const twins = { root: '/home/mercy/CODE_FILES', names: ['GO_UDP', 'old/GO_UDP'] };

describe('a PC that has not answered after 10 s', () => {
  it.each([
    ['the projects', undefined, 'claude.projects', {}],
    ['the past chats', 'project:GO_UDP', 'claude.project', {}],
    ['a folder whose name another has too', 'project:GO_UDP', 'claude.project', { 'claude.projects': twins }],
    ['the Claude login', 'claude', 'claude.account', {}],
    ['the GitHub login', 'github', 'claude.account', {}],
  ])('is asked once more for %s at "Try again"', async (_what, place, id, more) => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const view = open(place, { acts: { ...more, [id]: never } });
    await act(async () => { await vi.advanceTimersByTimeAsync(10_100); });
    const before = view.ran(id).length;
    await press('Try again');
    expect(view.ran(id).length).toBeGreaterThan(before);
  });
});
