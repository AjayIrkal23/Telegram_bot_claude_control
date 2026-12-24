import { act, cleanup, fireEvent, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, vi } from 'vitest';
import type { AreaDef, Job } from '../../core/index.ts';
import { currentPath } from '../../core/state/nav.ts';
import { renderApp } from '../../core/testing.tsx';
import area from './index.tsx';
import { forgetLogins } from './lib/login.ts';
import type { OpenRow, SessionDetail, SessionRow } from './types/claude.ts';

export const LINK = 'https://claude.ai/code?environment=env_1';
export const GO: SessionRow = {
  key: 'aaaaaaaaaa', label: 'GO_UDP', folder: '/home/mercy/CODE_FILES/GO_UDP', dead: false, stopping: false, since: new Date().setHours(9, 12, 0, 0) / 1000, url: LINK,
};
export const detail = (over: Partial<SessionDetail> = {}): SessionDetail => ({ ...GO, tail: 'Continue at the link\nReady', ...over });
export const CHATS = [{ id: 'chat-1', title: 'count the people', mtime: Date.now() / 1000 - 7200 }, { id: 'chat-2', title: '<b>bold</b>', mtime: Date.now() / 1000 - 86_400 * 3 }];
export const project = (over: object = {}) => ({ label: 'GO_UDP', folder: GO.folder, session: null, chats: CHATS, ...over });
export const openJob = (state: Job['state'], row: Partial<OpenRow>, over: Partial<Job> = {}): Job => ({
  id: 'j1', kind: 'claude.open', title: 'Start Claude in GO_UDP', state, progress: null, line: '', started: Date.now() / 1000, root: false,
  rows: [{ name: 'GO_UDP', chat: null, state: 'starting', ...row }], ...over,
});
export const stopJob = (state: Job['state'], key = GO.key): Job => ({ ...openJob(state, {}), id: 'j2', kind: 'claude.stop', rows: [{ key }] });

const stub = (id: string, tab: AreaDef['tab']): AreaDef => ({ id, tab, title: id, icon: () => null, order: 1, Page: () => null });
export const [CODE, TERMINAL] = [stub('code', 'files'), stub('terminal', 'terminal')];

type Answers = Record<string, unknown | ((args: any) => unknown)>;
type Options = Omit<NonNullable<Parameters<typeof renderApp>[1]>, 'act'> & { acts?: Answers };

/** The whole app, opened at the page Claude or a part of it; `acts` stand over what the PC usually answers. */
export function open(place?: string, { acts = {}, topics, areas = [area, CODE, TERMINAL], pc = 'mercy', ...options }: Options = {}) {
  const answers: Answers = {
    'claude.projects': { root: '/home/mercy/CODE_FILES', names: ['a b', 'GO_UDP', 'RLIPL'] }, 'claude.project': project(), 'claude.open': { job: 'j1' }, 'claude.stop': { job: 'j2' },
    'claude.account': { claude: 'ajay@example.com (Max)', github: 'AjayIrkal23' }, ...acts,
  };
  const view = renderApp([pc, 'settings', 'claude', ...(place === undefined ? [] : [place])], {
    ...options, pc, page: pc, areas, topics: { claude: { rows: [] }, jobs: { rows: [] }, ...topics },
    act: (id, args) => { const given = answers[id]; return typeof given === 'function' ? given(args) : given; },
  });
  const { link } = view;
  return {
    ...view, answers,
    ran: (id: string) => link.ran.filter((one) => one.id === id).map(({ args }) => args),
    tell: (topic: string, data: unknown) => act(async () => { link.tell(topic, data); }),
    jobs: (...rows: Job[]) => act(async () => { link.tell('jobs', { rows }); }),
  };
}

/** What a phone shows: an open question, else what he has chosen from the list, else the list. Without a style sheet all three stand there. */
export function seen() {
  const panes = document.querySelector('.panes');
  const pane = (panes?.hasAttribute('data-open') ? panes.lastElementChild : panes?.firstElementChild) as HTMLElement | null | undefined;
  return within(document.querySelector<HTMLElement>('dialog[open]') ?? pane ?? document.body);
}
export async function press(name: string | RegExp): Promise<void> {
  const found = await waitFor(() => seen().getByRole('button', { name }));
  await act(async () => { fireEvent.click(found); });
}
export async function type(label: string, value: string): Promise<void> {
  const found = await waitFor(() => seen().getByLabelText(label));
  await act(async () => { fireEvent.change(found, { target: { value } }); });
}
export const button = (name: string | RegExp) => seen().queryByRole('button', { name }) as HTMLButtonElement | null;
export const reads = (text: string | RegExp) => waitFor(() => seen().getByText(text));
/** The question has gone. */
export const answered = () => waitFor(() => { if (document.querySelector('dialog[open]')) throw new Error('a question is still open'); });
/** All that the page keeps in the browser. */
export const kept = () => JSON.stringify([{ ...sessionStorage }, { ...localStorage }]);
export const place = () => currentPath().slice(3).join('/');
/** Everything that stands there, short messages too. */
export const page = () => document.body.textContent ?? '';

export const opened = vi.fn();
export function clean(): void {
  beforeEach(() => { opened.mockClear(); vi.stubGlobal('open', opened); });
  afterEach(() => { cleanup(); forgetLogins(); sessionStorage.clear(); vi.useRealTimers(); vi.unstubAllGlobals(); });
}
