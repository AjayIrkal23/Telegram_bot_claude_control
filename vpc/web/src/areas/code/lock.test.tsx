import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { go } from '../../core/state/nav.ts';
import { typePin } from '../../core/testing.tsx';
import { AT, FakeDisk, PROJECT } from './testing/disk.ts';
import { editorOf, flush, openPage, press, type, useLayout, type Opened } from './testing/page.tsx';
import { closeDesks } from './work/desk.ts';

/** The lock comes in the middle of work: after 15 minutes without a touch, or because he wants it (ui-code.md 6, security.md 4.19). */
beforeEach(() => { useLayout(); });
afterEach(() => { closeDesks(); vi.restoreAllMocks(); });

const lock = (view: Opened, reason = 'idle') => settle(async () => { view.link.set({ unlocked: false, unlockedUntil: null }); view.link.emit({ type: 'locked', reason }); });
const click = (name: string | RegExp) => settle(async () => { fireEvent.click(screen.getAllByRole('button', { name })[0]); });
/** The sheet that asks for the unlock, and not the one before it that is still on its way out. */
const sheet = () => waitFor(() => {
  const all = [...document.querySelectorAll<HTMLElement>('dialog[open]')];
  if (all.length !== 1 || 'closing' in all[0].dataset) throw new Error('nobody asks');
  return within(all[0]);
});
const no = async () => { const asks = await sheet(); await settle(async () => { fireEvent.click(asks.getByRole('button', { name: 'Close' })); }); };
const yes = async () => { await sheet(); await typePin(); };
const text = () => editorOf().state.doc.toString();
const shown = () => document.body.textContent!;
const ONE = () => new FakeDisk({ [AT]: 'one\ntwo\n' });

it('what he has not saved stays before him and is a draft at once; everything else is behind the unlock', async () => {
  const view = await openPage({ disk: ONE() });
  await type('mine ');
  await lock(view);
  await no();
  expect([text(), view.drafts.kept.get(AT)?.text]).toEqual(['mine one\ntwo\n', 'mine one\ntwo\n']);
  expect(screen.getByText('mercy is locked. What you have not saved stays here, also as a draft.')).toBeTruthy();
  expect(screen.queryByRole('tree')).toBeNull();
  expect(screen.queryByText(/face_detect|camera-by-name/)).toBeNull();
  await type('more ');
  // In the notice itself: with the keyboard of a phone open, nothing else of the app is in view.
  await settle(async () => { fireEvent.click(within(screen.getByText(/What you have not saved stays here/).parentElement!).getByRole('button', { name: 'Unlock mercy' })); });
  await no();
  await settle(async () => view.link.set({ unlocked: true }));
  await waitFor(() => expect(screen.getByRole('tree')).toBeTruthy());
  expect(text()).toBe('mine more one\ntwo\n');
  for (let i = 0; i < 12; i += 1) await press('z', { ctrlKey: true }, editorOf().contentDOM);
  expect([text(), view.disk.text(), view.saved().length]).toEqual(['one\ntwo\n', 'one\ntwo\n', 0]);
});

it('Save asks for the unlock and goes on by itself; without the unlock nothing is lost', async () => {
  const view = await openPage({ disk: ONE() });
  await type('mine ');
  await lock(view);
  await no();
  await click('Save');
  await no();
  await waitFor(() => expect(screen.getByText('Not saved: mercy is locked.')).toBeTruthy());
  expect([text(), view.disk.text(), view.saved().length]).toEqual(['mine one\ntwo\n', 'one\ntwo\n', 0]);
  await press('s', { ctrlKey: true }, editorOf().contentDOM);
  await yes();
  await waitFor(() => expect(view.disk.text()).toBe('mine one\ntwo\n'));
  await waitFor(() => expect(view.desk.active?.dirty).toBe(false));
  expect([view.saved().length, view.drafts.kept.size]).toEqual([1, 0]);
});

/** The unlock, and the answers to a read from before, to the watch and to the saving; a saving is answered only after the unlock. All the steps in between: work/orders.test.ts. */
const ORDERS = ['read', 'watch', 'save'].flatMap((one, _, all) => all.filter((two) => two !== one).map((two) => [one, two, all.find((three) => three !== one && three !== two)!]))
  .flatMap((order) => order.map((_, at) => [...order.slice(0, at), 'unlock', ...order.slice(at)])).filter((order) => order.indexOf('unlock') < order.indexOf('save'));
it.each(ORDERS)('Claude has written in the meantime, and the answers come as %s, %s, %s, %s: he sees both, and nobody is written over', async (...order) => {
  const disk = ONE();
  const answers: Record<string, () => void> = {};
  const later = (name: string) => new Promise<void>((come) => { answers[name] = come; });
  const saved = later('save');
  const view = await openPage({ disk, acts: { 'code.save': async ({ path, text: sent, sha256 }: any) => {
    const answer = await disk.save(path, sent, sha256).then((done) => () => done, (error) => () => { throw error; });
    await saved;
    return answer();
  } } });
  await type('mine ');
  disk.slow = later('read');                                                        // the PC reads the old text now, and its answer is on its way
  await settle(async () => { view.link.tell('code_files', { rows: [{ path: AT, sha256: 'another', size: 1, mtime: 1 }] }); });
  await waitFor(() => expect(disk.slow).toBeNull());
  await lock(view);
  await no();
  disk.write(AT, 'by Claude\n');
  await click('Save');
  const rows = await disk.rows([AT]);
  for (const step of order) {
    if (step === 'unlock') { await yes(); await waitFor(() => expect(view.saved()).toHaveLength(1)); } else if (step === 'watch') await settle(async () => { view.link.tell('code_files', { rows }); });
    else await settle(async () => { answers[step](); });
    await flush();
  }
  expect((await screen.findByRole('alert')).textContent).toContain('app.ts was changed on mercy');
  expect([text(), disk.text()]).toEqual(['mine one\ntwo\n', 'by Claude\n']);
  await click('Save');                                                              // shows both first
  await waitFor(() => expect(document.querySelector('.cm-deletedChunk')?.textContent).toContain('by Claude'));
  expect([text(), disk.text(), view.saved().length]).toEqual(['mine one\ntwo\n', 'by Claude\n', 1]);
});

it('each of them once', () => { expect([ORDERS.length, new Set(ORDERS.map(String)).size]).toEqual([12, 12]); });

it.each([
  ['a file with a secret', { secret: true }, 'mine ', 'idle', false], ['a secret that he has just typed', {}, "t = 'ghp_EXAMPLE0EXAMPLE0EXAMPLE' ", 'expired', false],
  ['"Lock everything"', {}, 'mine ', 'lock_all', true], ['the way in turned off', {}, 'mine ', 'off', true],
])('%s: the text leaves the screen, says what becomes of it, and is there again after the unlock', async (_, more, typed, reason, draft) => {
  const disk = new FakeDisk();
  disk.write(AT, 'one\n', more);
  const view = await openPage({ disk });
  await type(typed);
  await lock(view, reason);
  if (reason === 'idle' || reason === 'expired') await no();
  expect(shown()).not.toContain(typed.trim());
  expect(screen.queryByRole('textbox', { name: /on mercy$/ })).toBeNull();
  expect(screen.getByText(draft ? 'One file is not saved. It is here again after the unlock.' : 'One file is not saved. It is here again after the unlock. There is no draft of it: keep this page open.')).toBeTruthy();
  expect(view.drafts.kept.size).toBe(draft ? 1 : 0);
  await settle(async () => view.link.set({ unlocked: true }));
  await waitFor(() => expect(text()).toBe(`${typed}one\n`));
});

it('in a browser that is his for today only, the text leaves the screen too', async () => {
  const view = await openPage({ disk: ONE() });
  await settle(async () => view.link.set({ guest: true }));
  await type('mine ');
  await lock(view);
  expect(screen.queryByRole('textbox', { name: /on mercy$/ })).toBeNull();
  expect(view.drafts.kept.size).toBe(0);
});

it('what is saved, and what was not on the screen, is not shown', async () => {
  const view = await openPage({ disk: ONE() });
  await lock(view);
  expect(screen.queryByRole('textbox', { name: /on mercy$/ })).toBeNull();
  await settle(async () => view.link.set({ unlocked: true }));
  await waitFor(() => expect(text()).toBe('one\ntwo\n'));
  await type('mine ');
  await settle(async () => go(['mercy', 'terminal']));
  await lock(view);
  await settle(async () => go(['mercy', 'files', 'code']));
  expect(screen.queryByRole('textbox', { name: /on mercy$/ })).toBeNull();
  expect(shown()).not.toContain('mine');
});

it('taken off the list of the PC while he is on another page: nothing of his files stays, neither here nor in the storage', async () => {
  const view = await openPage({ disk: ONE() });
  await type('mine ');
  await settle(async () => go(['mercy', 'overview']));
  expect(localStorage.getItem('vpc-code:mercy')).toContain('app.ts');
  await settle(async () => view.link.set({ state: 'unpaired', unlocked: false }));
  expect([localStorage.getItem('vpc-code:mercy'), view.desk.files]).toEqual([null, []]);
});

it('a file on its way when the lock comes is read after the unlock', async () => {
  let locked = true;
  const disk = ONE();
  const view = await openPage({ path: [PROJECT.root], disk, acts: { 'code.open': ({ path }: any) => { if (locked && path === AT) throw new VpcError('locked', 'mercy is locked.'); return disk.open(path); } } });
  await settle(async () => { await view.desk.arrive(AT, { folder: false }); });
  await lock(view);
  locked = false;
  await settle(async () => view.link.set({ unlocked: true }));
  await flush(20);
  await waitFor(() => expect(text()).toBe('one\ntwo\n'));
});
