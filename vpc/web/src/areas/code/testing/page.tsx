import { act as settle, configure, screen, waitFor } from '@testing-library/react';
import { EditorView } from '@codemirror/view';
import { vi } from 'vitest';
import { renderApp, type RenderAreaOptions } from '../../../core/testing.tsx';
import { readClient } from '../../../core/telegram/telegram.ts';
import area from '../index.tsx';
import { forgetNames } from '../project/FindFile.tsx';
import { forgetSearches } from '../project/useSearch.ts';
import { forgetTrees } from '../project/useTree.ts';
import { closeDesks, Desk, deskOf } from '../work/desk.ts';
import { AT, FakeDisk, FakeDrafts, PROJECT } from './disk.ts';
import { files as FILES, GIT, list } from './project.ts';

/** A test waits for what has to come, not for one second: on a busy PC an answer takes longer, and that is no fault. */
configure({ asyncUtilTimeout: 15_000 });
vi.setConfig({ testTimeout: 40_000 });

/** jsdom draws nothing: the editor gets the sizes that it asks for, and every line is in view. */
export function useLayout(width = 1440): void {
  const box = () => ({ x: 0, y: 0, top: 0, left: 0, right: width, bottom: 800, width, height: 800, toJSON: () => ({}) });
  Range.prototype.getClientRects = () => [box()] as unknown as DOMRectList;
  Range.prototype.getBoundingClientRect = box as () => DOMRect;
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width);
}

const own = navigator.userAgent;
export const PHONE = 'Mozilla/5.0 (Linux; Android 16; Pixel 9) Mobile';
export const APPLE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X)';
export const agent = (value = own): void => { Object.defineProperty(navigator, 'userAgent', { value, configurable: true }); readClient(); };

export type Opened = Awaited<ReturnType<typeof openPage>>;
export const flush = (ms = 0) => settle(async () => { await new Promise((done) => { setTimeout(done, ms); }); });

/** The whole app at the page of the editor, with a disk that answers like the PC. `acts` stand over it. */
export async function openPage({ path = [AT], disk = new FakeDisk(FILES()), drafts = new FakeDrafts(), acts = {}, topics = {}, pc = 'mercy', ...options }: RenderAreaOptions & {
  path?: string[]; disk?: FakeDisk; drafts?: FakeDrafts; acts?: Record<string, unknown>;
} = {}) {
  forgetTrees(); forgetNames(); forgetSearches();
  closeDesks((name) => new Desk(name, drafts), [pc]);
  history.replaceState(null, '');
  const answer = (id: string, args: any): unknown => {
    if (id in acts) { const given = acts[id]; return typeof given === 'function' ? given(args) : given; }
    if (id === 'code.open') return disk.open(args.path);
    if (id === 'code.save') return disk.save(args.path, args.text, args.sha256);
    if (id === 'files.list') return list(args);
    if (id === 'code.names') return { names: [...disk.files.keys()].map((one) => one.slice(PROJECT.root.length + 1)), more: false };
    if (id === 'code.diff') return { old: null, new: disk.text(args.path) ?? null };
    if (id === 'term.folders') return { home: '/home/mercy', recent: [], projects: [{ name: 'face_detect', path: PROJECT.root }, { name: 'rokotoko', path: '/home/mercy/CODE_FILES/rokotoko' }] };
    return undefined;
  };
  const view = renderApp([pc, 'files', 'code', ...path], { pc, areas: [area], act: answer, topics: { git: GIT, terms: { rows: [] }, claude: { rows: [] }, jobs: { rows: [] }, ...topics }, ...options });
  if (options.unlocked !== false) {
    await waitFor(() => {
      const { arriving, active } = deskOf(pc);
      if (!document.querySelector('[data-room]') || arriving || ['waiting', 'reading'].includes(active?.phase ?? '')) throw new Error('still loading');
    });
  }
  await flush();
  const desk = deskOf(pc);
  /** The PC tells of the open files, as every three seconds. */
  const tells = async () => { const rows = await disk.rows(desk.files.map(({ path: one }) => one)); await settle(async () => { view.link.tell('code_files', { rows }); }); await flush(20); };
  return { ...view, disk, drafts, desk, tells, saved: () => disk.asked };
}

export const editorOf = (name: RegExp | string = /on mercy$/): EditorView => EditorView.findFromDOM(screen.getAllByRole('textbox', { name })[0] as HTMLElement)!;
/** As the keyboard does it: at the cursor, one change for each sign. */
export const type = (text: string, view = editorOf()) => settle(async () => { for (const sign of text) view.dispatch({ ...view.state.replaceSelection(sign), userEvent: 'input.type' } as never); });
export const press = (key: string, init: KeyboardEventInit = {}, target: Element = document.activeElement ?? document.body) =>
  settle(async () => { target.dispatchEvent(new KeyboardEvent('keydown', { key, code: key === '`' ? 'Backquote' : key.length === 1 ? `Key${key.toUpperCase()}` : key, bubbles: true, cancelable: true, ...init })); });
