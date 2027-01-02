import { act as settle, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../../core/index.ts';
import { FakeDisk, PROJECT } from '../testing/disk.ts';
import { agent, openPage, PHONE, press, type, useLayout } from '../testing/page.tsx';
import { files, HITS, list } from '../testing/project.ts';
import { closeDesks } from '../work/desk.ts';
import { Lines } from './Lines.tsx';

beforeEach(() => { useLayout(); });
afterEach(() => { closeDesks(); agent(); vi.restoreAllMocks(); });
const click = (target: Element) => settle(async () => { fireEvent.click(target); });
const at = (name: string) => `${PROJECT.root}/${name}`;
const names = () => screen.getAllByRole('treeitem').map((row) => row.querySelector('.name')?.textContent);
const item = (name: string) => screen.getAllByRole('treeitem').find((row) => row.querySelector('.name')?.textContent === name)!;

describe('the list', () => {
  const Rows = ({ items, chosen, onOpen = () => {} }: { items: string[]; chosen: string; onOpen?: (one: string) => void }) => (
    <Lines items={items} role="tree" label="Files" chosen={items.indexOf(chosen)} keyOf={(one) => one} onOpen={onOpen} render={(one) => one} />
  );
  const many = (from: string, count: number) => Array.from({ length: count }, (_, i) => `${from}${i}`);

  it('stays where he is when rows come in above the open file, and goes there only when another file is opened', () => {
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(360);
    const [before, after] = [many('a', 5), many('z', 200)];
    const view = render(<Rows items={[...before, ...after]} chosen="z100" />);
    const tree = screen.getByRole('tree');
    expect(tree.scrollTop).toBeGreaterThan(0);
    tree.scrollTop = 0;                                       // he looks at the top, and opens a folder there
    fireEvent.scroll(tree);
    view.rerender(<Rows items={[...before, ...many('new', 50), ...after]} chosen="z100" />);
    expect(tree.scrollTop).toBe(0);
    view.rerender(<Rows items={[...before, ...many('new', 50), ...after]} chosen="z150" />);
    expect(tree.scrollTop).toBeGreaterThan(0);
  });

  it('a heading is no choice: the arrows step over it, and neither a press nor Enter opens it', () => {
    const opened: string[] = [];
    render(<Lines items={['#one', 'a', '#two', 'b']} role="listbox" label="Changes" keyOf={(one) => one} heading={(one) => one.startsWith('#')} onOpen={(one) => opened.push(one)} render={(one) => one} />);
    const list = screen.getByRole('listbox');
    const key = (name: string) => fireEvent.keyDown(list, { key: name });
    expect(screen.getAllByRole('option').map((row) => row.textContent)).toEqual(['a', 'b']);
    fireEvent.click(screen.getByText('#two'));
    for (const name of ['Enter', 'ArrowDown', 'Enter', 'ArrowUp', 'Enter', 'ArrowUp', 'Enter', 'End', 'Enter', 'Home', 'Enter']) key(name);
    expect(opened).toEqual(['a', 'b', 'a', 'a', 'b', 'a']);
  });

  it('the arrows go on from the row that he had, also when Claude has made a file above it', () => {
    const opened: string[] = [];
    const show = (items: string[]) => <Rows items={items} chosen="" onOpen={(one) => opened.push(one)} />;
    const view = render(show(['a', 'b', 'c']));
    const tree = screen.getByRole('tree');
    fireEvent.keyDown(tree, { key: 'ArrowDown' });
    view.rerender(show(['a', 'aa', 'b', 'c']));
    fireEvent.keyDown(tree, { key: 'Enter' });
    expect(opened).toEqual(['b']);
  });
});

it('a new name is not one under which his unsaved text stands: there would be two tabs of that name, and one draft for both', async () => {
  const view = await openPage({ path: [at('src/guard.py')], acts: { 'files.rename': true } });
  await settle(async () => { await view.desk.arrive(at('src/app.ts'), { folder: false }); });
  await type('mine ');
  view.disk.files.delete(at('src/app.ts'));                                       // Claude has thrown it away
  await view.tells();
  await waitFor(() => expect(names()).toContain('guard.py'));
  fireEvent.contextMenu(item('guard.py').firstElementChild!);
  await click(await screen.findByText('Rename'));
  fireEvent.change(screen.getByLabelText('New name'), { target: { value: 'app.ts' } });
  await click(screen.getByRole('button', { name: 'Rename' }));
  expect(within(screen.getByRole('dialog')).getByRole('alert').textContent).toBe('app.ts is open with text that is not saved. Save or close it first.');
  expect(view.link.ran.some(({ id }) => id === 'files.rename')).toBe(false);
});

describe('the tree', () => {
  it('a folder that he may not read says so, instead of closing without a word', async () => {
    await openPage({ path: [PROJECT.root], acts: { 'files.list': (args: { path: string; page: number }) => { if (args.path === at('models')) throw new VpcError('refused', 'You may not read this folder.'); return list(args); } } });
    await waitFor(() => expect(names()).toContain('models'));
    await click(item('models'));
    expect(await screen.findByText('You may not read this folder.')).toBeTruthy();
    expect(item('models').getAttribute('aria-expanded')).toBe('false');
  });

  it('of a project with nothing in it says so', async () => {
    await openPage({ path: [PROJECT.root], acts: { 'files.list': ({ path }: { path: string }) => ({ path, parent: null, entries: [], total: 0, page_size: 200 }) } });
    expect(await screen.findByText('face_detect is empty.')).toBeTruthy();
  });

  it('shows a new file also when the look at the folder began before it was made', async () => {
    const disk = new FakeDisk(files());
    let hold: Promise<void> | null = null;
    let go = () => {};
    let made = false;
    const page = async (args: { path: string; page: number }) => {
      const answer = list(args);
      const now = { ...answer, entries: args.path === PROJECT.root && !args.page && made ? [...answer.entries, { name: 'new.py', type: 'file', size: 0 }] : answer.entries };
      if (args.path === PROJECT.root) await hold;
      return now;
    };
    const view = await openPage({ path: [PROJECT.root], disk, acts: { 'files.list': page } });
    await waitFor(() => expect(names()).toContain('README.md'));
    hold = new Promise<void>((done) => { go = done; });
    await settle(async () => view.desk.stir.ring());                      // a look is on its way
    made = true;
    await settle(async () => view.desk.stir.ring());                      // he has made the file
    hold = null;
    await settle(async () => go());
    await waitFor(() => expect(names()).toContain('new.py'));
  });
});

describe('the search', () => {
  const job = { id: 'j1', title: 'Search', kind: 'code.search', state: 'done', progress: 1, line: '12 files searched', rows: [] as typeof HITS, started: 1, root: false };
  const field = () => screen.getByLabelText('Search in face_detect');
  const look = async (text: string) => {
    await press('f', { ctrlKey: true, shiftKey: true });
    fireEvent.change(field(), { target: { value: text } });
    await click(screen.getByRole('button', { name: 'Search' }));
  };

  it('names the word that was looked for, not the one that he is typing now', async () => {
    await openPage({ topics: { jobs: { rows: [job] } }, acts: { 'code.search': { job: 'j1' } } });
    await look('guard');
    await waitFor(() => expect(screen.getByText('"guard" is in no file. 12 files searched.')).toBeTruthy());
    await settle(async () => { fireEvent.change(field(), { target: { value: 'camera' } }); });
    expect(screen.queryByText(/"camera" is in no file/)).toBeNull();
  });

  it('begins anew when a switch is changed while it runs, so that the switches say what is looked for', async () => {
    const view = await openPage({ topics: { jobs: { rows: [{ ...job, state: 'running' }] } }, acts: { 'code.search': { job: 'j1' } } });
    await look('guard');
    await click(screen.getByRole('button', { name: 'Whole words' }));
    expect(view.link.ran.filter(({ id }) => id === 'code.search').map(({ args }) => args.word)).toEqual([false, true]);
  });

  it('that the PC no longer knows has ended: it does not run for ever', async () => {
    const view = await openPage({ topics: { jobs: { rows: [{ ...job, state: 'running', rows: HITS.slice(0, 1) }] } }, acts: { 'code.search': { job: 'j1' } } });
    await look('guard');
    await waitFor(() => expect(screen.getByText('1 line in 1 file so far')).toBeTruthy());
    await settle(async () => view.link.tell('jobs', { rows: [] }));                // its service was started anew
    expect(await screen.findByText(/^1 line in 1 file\. Stopped/)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Search' })).toBeTruthy();
  });

  it('on a phone brings no keyboard over the places that it has found', async () => {
    agent(PHONE);
    useLayout(390);
    await openPage({ topics: { jobs: { rows: [{ ...job, rows: HITS }] } }, acts: { 'code.search': { job: 'j1' } } });
    const sheet = () => click(screen.getByRole('button', { name: /: files, search and changes$/ }));
    await sheet();
    await click(await screen.findByRole('tab', { name: 'Search' }));
    fireEvent.change(field(), { target: { value: 'guard' } });
    await click(screen.getByRole('button', { name: 'Search' }));
    const places = async () => (await screen.findAllByRole('option')).filter((row) => row.querySelector('mark'));
    await click((await places())[0]);
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    await sheet();                                                                // he wants the next one
    expect((await places()).length).toBeGreaterThan(1);
    expect(document.activeElement).not.toBe(field());
  });
});
