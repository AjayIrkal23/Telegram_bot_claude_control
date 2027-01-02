import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { currentPath, go, startNav } from '../../core/state/nav.ts';
import { bars } from '../overview/testing/late.tsx';
import { sha256 } from './lib/shape.ts';
import { AT, FakeDisk, FakeDrafts, PROJECT } from './testing/disk.ts';
import { editorOf, flush, openPage, press, type, useLayout } from './testing/page.tsx';
import { closeDesks } from './work/desk.ts';

beforeEach(() => { useLayout(); });
afterEach(() => { closeDesks(); vi.restoreAllMocks(); });

const button = (name: string | RegExp) => screen.getByRole('button', { name });
const text = () => editorOf().state.doc.toString();
const click = (name: string | RegExp) => settle(async () => { fireEvent.click(button(name)); });
const tabs = () => within(screen.getByRole('tablist', { name: 'Open files' })).getAllByRole('tab').map((tab) => tab.textContent);

describe('one file', () => {
  it('opens at the line that the address names, once', async () => {
    const view = await openPage({ path: [AT, '27'] });
    expect(view.link.ran.filter(({ id }) => id === 'code.open').map(({ args }) => args)).toEqual([{ path: AT }]);
    const { state } = editorOf();
    expect(state.doc.lineAt(state.selection.main.head).number).toBe(27);
    expect(screen.getByText('Line 27, column 1')).toBeTruthy();
    // Coming back he is where he was, not at the line from which he began.
    await settle(async () => editorOf().dispatch({ selection: { anchor: 0 } }));
    await settle(async () => go(['mercy', 'terminal']));
    expect(screen.queryByText(/^Line/)).toBeNull();
    startNav([]);
    const before = { path: ['mercy', 'files', 'code', AT, '27'], depth: 0, codeSeen: AT };          // as the browser gives it back
    await settle(async () => { history.replaceState(before, ''); window.dispatchEvent(new PopStateEvent('popstate', { state: before })); });
    await waitFor(() => expect(screen.getByText('Line 1, column 1')).toBeTruthy());
  });

  it('does not draw the start page on the way to a file that the address names', async () => {
    const view = await openPage();
    expect(view.link.ran.filter(({ id }) => id === 'term.folders')).toEqual([]);
  });

  it('waits for no text of a PC that does not answer', async () => {
    const view = await openPage({ unlocked: false });
    await settle(async () => view.link.set({ state: 'offline' }));
    expect(screen.getByText('mercy does not answer.')).toBeTruthy();
    expect(await bars()).toEqual([]);
  });

  it('gives back what it got: no sign more, no sign less', async () => {
    const disk = new FakeDisk({ [AT]: '\ufeffone\r\ntwo\r\n' });
    await openPage({ disk });
    await type('X');
    expect(tabs()).toEqual(['app.ts']);
    expect(screen.getByLabelText('not saved')).toBeTruthy();
    await press('s', { ctrlKey: true });
    await waitFor(() => expect(disk.text()).toBe('\ufeffXone\r\ntwo\r\n'));
    await waitFor(() => expect(screen.queryByLabelText('not saved')).toBeNull());
    expect(screen.getByText('Saved')).toBeTruthy();
    // A press on what stands about the text keeps the cursor in it, so closing the menu brings him back.
    expect(fireEvent.mouseDown(screen.getByText(/CRLF, TypeScript$/))).toBe(false);
    // A button: Enter and Space on it are the browser's own, so the keyboard does what a tap does.
    await settle(async () => { fireEvent.click(screen.getByRole('button', { name: /CRLF, TypeScript$/ })); });
    expect(await screen.findByRole('dialog')).toBeTruthy();
  });

  it('says "Saved" only when the PC has said so', async () => {
    let answer: () => void = () => {};
    const view = await openPage({ acts: { 'code.save': () => new Promise((_, bad) => { answer = () => bad(new VpcError('failed', 'The disk is full.', { reason: 'full' })); }) } });
    await type('X');
    await click('Save');
    expect(screen.queryByText('Saved')).toBeNull();
    expect(screen.getByText('Saving')).toBeTruthy();
    await flush(20);
    await settle(async () => answer());
    await waitFor(() => expect(screen.getByText('Not saved: The disk is full.')).toBeTruthy());
    expect([text().startsWith('X'), view.desk.active?.dirty]).toEqual([true, true]);
  });

  it('that may not be written can be read', async () => {
    const disk = new FakeDisk();
    disk.write(AT, 'one\n', { readOnly: true });
    await openPage({ disk });
    expect(editorOf().state.readOnly).toBe(true);
    expect(screen.getByText('Only to read')).toBeTruthy();
    expect((button('Save') as HTMLButtonElement).disabled).toBe(true);
  });

  it.each([
    ['large', { reason: 'large', size: 14_680_064 }, 'data.json has 14 MB. The editor takes up to 2 MB.'], ['binary', { reason: 'binary' }, 'data.json is no text.'],
  ])('that is too much for an editor is looked into as the Files tab shows it, or downloaded: %s', async (_, extra, says) => {
    const path = `${PROJECT.root}/data.json`;
    const view = await openPage({ path: [path], acts: { 'code.open': () => { throw new VpcError('refused', 'No.', extra); },
      'files.stat': { name: 'data.json', type: 'file', size: 14_680_064, mtime: 1_766_480_000, mime: 'application/json', path }, 'files.read': { text: '{"first": 1}\n', size: 14_680_064, binary: false } } });
    expect(screen.getByText(says)).toBeTruthy();
    expect(button('Download')).toBeTruthy();
    await click('Look into it');
    expect(within(await screen.findByRole('dialog')).getByText('data.json')).toBeTruthy();
    await waitFor(() => expect(view.link.ran.filter(({ id }) => id === 'files.read').map(({ args }) => args.path)).toEqual([path]));
    expect(currentPath()).toEqual(['mercy', 'files', 'code', path]);
  });

  it('a door that was closed is no removal: what he had open stays; taken off the list, nothing does', async () => {
    const view = await openPage({ disk: new FakeDisk({ [AT]: 'one\n' }) });
    await type('mine ');
    const kept = () => [view.desk.files.length, Boolean(localStorage.getItem('vpc-code:mercy')?.includes('app.ts'))];
    await settle(async () => view.link.set({ state: 'unpaired', unlocked: false, refusal: { code: 'door_closed', msg: '' } }));
    expect(kept()).toEqual([1, true]);
    await settle(async () => view.link.set({ state: 'unpaired', refusal: { code: 'revoked', msg: '' } }));
    expect(kept()).toEqual([0, false]);
  });

  it('of somebody else opens as root, through vpc-root, and leaves no draft', async () => {
    let written = '';
    const more = { 'code.open': () => { throw new VpcError('refused', 'No permission.', { reason: 'permission' }); }, 'rfiles.read': { text: 'user www-data;\n', size: 15, binary: false, sha256: 'a'.repeat(64) }, 'rfiles.stat': { mtime: 5 },
      'rfiles.write': ({ text: sent, sha256: over }: any) => { written = `${over.slice(0, 2)} ${sent}`; return { size: 1, sha256: 'b'.repeat(64) }; } };
    const view = await openPage({ path: ['/etc/nginx.conf'], acts: more });
    await click('Open as root on mercy');
    await waitFor(() => expect(text()).toBe('user www-data;\n'));
    expect(currentPath()).toEqual(['mercy', 'files', 'code', '/etc/nginx.conf', '', 'root']);
    expect(within(screen.getByRole('tablist', { name: 'Open files' })).getByText('root')).toBeTruthy();
    await type('# ');
    await click('Save');
    await waitFor(() => expect(written).toBe('aa # user www-data;\n'));
    expect(view.link.ran.filter(({ id }) => id.startsWith('rfiles')).every(({ signed }) => signed)).toBe(true);
    expect([view.drafts.kept.size, view.desk.active?.draft, localStorage.getItem('vpc-code:mercy')?.includes('nginx')]).toEqual([0, 'root', false]);
  });
});

describe('Claude writes in the same file', () => {
  it('nothing of his: the new text appears', async () => {
    const view = await openPage({ disk: new FakeDisk({ [AT]: 'one\n' }) });
    view.disk.write(AT, 'one\ntwo\n');
    await view.tells();
    await waitFor(() => expect(text()).toBe('one\ntwo\n'));
    expect(document.querySelectorAll('.cm-flash').length).toBeGreaterThan(0);
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('his own changes: he compares, takes a piece over, and saves over what he has seen', async () => {
    const view = await openPage({ disk: new FakeDisk({ [AT]: 'a\nb\nc\nd\ne\nf\n' }) });
    await type('mine ');
    view.disk.write(AT, 'a\nb\nc\nd\ne\nf, by Claude\n');
    await view.tells();
    expect((await screen.findByRole('alert')).textContent).toMatch(/^app\.ts was changed on mercy at \d\d:\d\d\./);
    await press('s', { ctrlKey: true });                                          // Save shows both first
    expect(view.saved()).toHaveLength(0);
    expect(screen.getByText(/green is yours/)).toBeTruthy();
    const pieces = screen.getAllByRole('button', { name: "Take mercy's" });
    expect(pieces.length).toBe(3);                                                // two pieces, and all of it
    await settle(async () => { fireEvent.click(document.querySelectorAll('.cm-chunkButtons')[1].querySelector('button:last-child')!); });
    await waitFor(() => expect(text()).toBe('mine a\nb\nc\nd\ne\nf, by Claude\n'));
    await click('Save mine');
    await waitFor(() => expect(view.disk.text()).toBe('mine a\nb\nc\nd\ne\nf, by Claude\n'));
    expect(view.saved()[0].sha256).toBe(await sha256('a\nb\nc\nd\ne\nf, by Claude\n'));
    await waitFor(() => expect(screen.queryByText(/green is yours/)).toBeNull());
  });

  it('in the very moment of saving: he sees both and loses none', async () => {
    const view = await openPage({ disk: new FakeDisk({ [AT]: 'one\n' }) });
    await type('mine ');
    view.disk.before = () => view.disk.write(AT, 'one, by Claude\n');
    await click('Save');
    expect((await screen.findByRole('alert')).textContent).toContain('app.ts was changed on mercy');
    expect([view.disk.text(), text(), view.desk.active?.dirty]).toEqual(['one, by Claude\n', 'mine one\n', true]);
    await click('Compare');
    expect(document.querySelector('.cm-deletedChunk')?.textContent).toContain('one, by Claude');
    expect(document.querySelector('.cm-content')?.textContent).toContain('mine one');
  });

  it('takes the file away: he can save it again', async () => {
    const view = await openPage({ disk: new FakeDisk({ [AT]: 'one\n' }) });
    view.disk.files.delete(AT);
    await view.tells();
    await waitFor(() => expect(screen.getByText('app.ts is gone on mercy.')).toBeTruthy());
    expect(screen.queryByText('Saved')).toBeNull();                               // not in the line of state, which stands below it
    await click('Save it again');
    await waitFor(() => expect(view.disk.text()).toBe('one\n'));
    await waitFor(() => expect(screen.queryByText('app.ts is gone on mercy.')).toBeNull());
  });
});

describe('what is not saved', () => {
  it('outlives another page and a lock, and closing asks', async () => {
    const view = await openPage();
    await type('mine ');
    await settle(async () => go(['mercy', 'terminal']));
    expect(screen.queryByRole('textbox', { name: /on mercy$/ })).toBeNull();
    await settle(async () => go(['mercy', 'files', 'code']));
    await waitFor(() => expect(text().startsWith('mine import')).toBe(true));
    await settle(async () => view.link.set({ unlocked: false }));
    expect(screen.queryByRole('tree')).toBeNull();                                // what a lock leaves on the screen: lock.test.tsx
    await settle(async () => view.link.set({ unlocked: true }));
    await waitFor(() => expect(text().startsWith('mine import')).toBe(true));

    await click('Close app.ts');
    expect(await screen.findByText('app.ts is not saved')).toBeTruthy();
    await click('Cancel');
    expect(view.desk.files).toHaveLength(1);
    await click('Close app.ts');
    await settle(async () => { fireEvent.click(within(screen.getAllByRole('dialog').at(-1)!).getByRole('button', { name: 'Save' })); });
    await waitFor(() => expect(view.desk.files).toHaveLength(0));
    expect(view.disk.text()?.startsWith('mine import')).toBe(true);
  });

  it('thrown away is thrown away', async () => {
    const view = await openPage();
    await type('mine ');
    await click('Close app.ts');
    await click('Throw away');
    expect([view.desk.files.length, view.saved().length]).toEqual([0, 0]);
  });

  it('comes back after a crash, with its dot', async () => {
    const disk = new FakeDisk({ [AT]: 'one\n' });
    const drafts = new FakeDrafts({ [AT]: { text: 'mine\n', sha256: await sha256('one\n'), at: 1 } });
    await openPage({ path: [], disk, drafts });
    await waitFor(() => expect(text()).toBe('mine\n'));
    expect(screen.getByLabelText('not saved')).toBeTruthy();
  });
});
