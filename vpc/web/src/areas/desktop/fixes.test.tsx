import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea, sayYes } from '../../core/testing.tsx';
import { AppsPage } from './AppsPage.tsx';
import { Arrangement } from './Arrangement.tsx';
import { ClipboardPage } from './ClipboardPage.tsx';
import { draftOf } from './displayModel.ts';
import { DisplaysPage } from './DisplaysPage.tsx';
import { answers, APPS, DISPLAYS, GUARD, monitor, PERMISSIONS, ROWS, WINDOWS } from './fixtures.ts';
import { useRowList } from './FreshRows.tsx';
import { GuardPage } from './GuardPage.tsx';
import { KeyboardPage } from './KeyboardPage.tsx';
import { accelerator, NONE } from './keys.ts';
import { MonitorSheet } from './MonitorSheet.tsx';
import { NotificationsPage } from './NotificationsPage.tsx';
import { Shortcuts } from './Shortcuts.tsx';
import { WindowsPage } from './WindowsPage.tsx';

const click = (element: HTMLElement) => act(async () => { fireEvent.click(element); });
const press = async (name: string | RegExp) => click(await screen.findByRole('button', { name }));
const settle = () => act(() => new Promise((done) => { setTimeout(done, 100); }));
const fails = (id: string, words: string, broken: () => boolean, more: Record<string, unknown> = {}) => (act_: string, args: any) => {
  if (act_ === id && broken()) throw new VpcError('failed', words);
  return answers(more)(act_, args);
};

describe('the page Keyboard when something is missing', () => {
  it('says once that the rows cannot be read, and trying again brings the whole page', async () => {
    let broken = true;
    renderArea(<KeyboardPage />, { act: fails('settings.list', 'gsettings did not answer.', () => broken) });
    await screen.findByText('gsettings did not answer.');
    await settle();
    expect(screen.getAllByRole('button', { name: 'Try again' })).toHaveLength(1);
    broken = false;
    await press('Try again');
    expect(await screen.findByText('Close window')).toBeTruthy();
    expect(await screen.findByText('Keyboard layouts')).toBeTruthy();
  });

  it('has no loader beside the message while the PC is locked', async () => {
    renderArea(<KeyboardPage />, { unlocked: false, act: (id) => { if (id === 'settings.list') throw new VpcError('locked', 'mercy is locked.'); return true; } });
    await screen.findByText('mercy is locked.');
    await act(() => new Promise((done) => { setTimeout(done, 300); }));      // a loader shows itself only after 150 ms
    expect(screen.queryByRole('status', { name: /^Loading/ })).toBeNull();
    expect(screen.getAllByText('mercy is locked.')).toHaveLength(1);
  });

  it('shows own shortcuts that the PC cannot run, greyed with the reason', async () => {
    const rows = ROWS.keyboard.map((row) => (row.id === 'custom' ? { ...row, absent: 'Only on GNOME' } : row));
    renderArea(<KeyboardPage />, { act: (id) => (id === 'settings.list' ? rows : true) });
    expect(await screen.findByText('Your own shortcuts')).toBeTruthy();
    expect(screen.getByText('Only on GNOME')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Add' })).toBeNull();
  });

  it('has no search and no "nothing found" where the PC names no shortcut at all', () => {
    renderArea(<Shortcuts rows={[]} reload={() => {}} />);
    expect(screen.queryByRole('searchbox')).toBeNull();
    expect(screen.queryByText('No shortcut has these words.')).toBeNull();
  });

  it('names a single letter as GNOME stores it', () => {
    expect(accelerator({ ...NONE, superKey: true }, 'E')).toBe('<Super>e');
    expect(accelerator({ ...NONE, alt: true }, 'Page_Up')).toBe('<Alt>Page_Up');
  });

  it('reads the rows again when the PC answers after it was away', async () => {
    const Listed = () => <p>{useRowList('notifications').rows?.length ?? 0} listed</p>;
    const view = renderArea(<Listed />, { act: answers() });
    await screen.findByText('3 listed');
    const reads = () => view.link.ran.filter((r) => r.id === 'settings.list').length;
    const before = reads();
    await act(async () => view.link.set({ state: 'offline' }));
    expect(reads()).toBe(before);
    await act(async () => view.link.set({ state: 'ready' }));
    await waitFor(() => expect(reads()).toBe(before + 1));
  });
});

describe('the sheet of an app', () => {
  const show = (act_: (id: string, args: any) => unknown = answers({ 'apps.icons': {}, 'apps.permissions': PERMISSIONS })) =>
    renderArea(<AppsPage />, { act: act_, topics: { apps: APPS } });

  it('says why its permissions cannot be read, and reads them again on request', async () => {
    let broken = true;
    show(fails('apps.permissions', 'flatpak did not answer.', () => broken, { 'apps.icons': {}, 'apps.permissions': PERMISSIONS }));
    await press(/^Firefox/);
    expect(await screen.findByText('flatpak did not answer.')).toBeTruthy();
    broken = false;
    await press('Try again');
    expect(await screen.findByRole('switch', { name: 'Camera' })).toBeTruthy();
  });

  it('says where a web address opens: in the browser of the PC, which need not be this app', async () => {
    show();
    await press(/^Calculator/);
    fireEvent.change(screen.getByLabelText('File or web address'), { target: { value: 'https://example.org' } });
    expect(screen.getByRole('button', { name: 'Open in browser' })).toBeTruthy();
    await press('Close');
    await press(/^Firefox/);
    fireEvent.change(await screen.findByLabelText('File or web address'), { target: { value: 'https://example.org' } });
    expect(screen.getByRole('button', { name: 'Open this' })).toBeTruthy();
  });

  it('keeps Start at login as he switched it, until the PC sends the list again', async () => {
    const view = show();
    const toggle = () => screen.getByRole('switch', { name: 'Start at login' }).getAttribute('aria-checked');
    await press(/^Calculator/);
    await click(screen.getByRole('switch', { name: 'Start at login' }));
    await sayYes();
    await waitFor(() => expect(toggle()).toBe('true'));
    await press('Close');
    await press(/^Calculator/);
    expect(toggle()).toBe('true');
    await act(async () => view.link.tell('apps', { rows: APPS.rows.map((row) => ({ ...row })) }));
    expect(toggle()).toBe('false');
  });
});

describe('the other pages', () => {
  // Opened in a browser instead of Telegram, a locked PC refuses the topic `displays` too.
  it.each([['Apps', <AppsPage />], ['Displays', <DisplaysPage />]])('says once that the PC is locked on the page %s', async (_, page) => {
    renderArea(page, { unlocked: false, topics: { displays: new VpcError('locked', 'mercy is locked.') }, act: (id) => { if (id === 'settings.list') throw new VpcError('locked', 'mercy is locked.'); return true; } });
    await screen.findByText('mercy is locked.');
    await settle();
    expect(screen.getAllByText('mercy is locked.')).toHaveLength(1);
  });

  it('says to select the text where the browser gives no clipboard', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
    renderArea(<ClipboardPage />, { act: answers({ 'clip.get': { text: 'abc' } }) });
    await press('Get from PC');
    await press('Copy');
    expect(await screen.findByText('Select the text and copy it.')).toBeTruthy();
  });

  it('shows why the displays could not be read again, beside what it has', async () => {
    const view = renderArea(<DisplaysPage />, { act: answers(), topics: { displays: DISPLAYS } });
    await screen.findByText('Monitors');
    await act(async () => view.link.tell('displays', new VpcError('failed', 'Mutter did not answer.')));
    expect(screen.getByRole('alert').textContent).toBe('Mutter did not answer.Try again');
    expect(screen.getByText('Monitors')).toBeTruthy();
  });

  it('shows why the windows could not be read again, and takes the letter from the program, not from "org"', async () => {
    const rows = [{ ...WINDOWS.rows[0], app: 'org.gnome.Nautilus.desktop', title: 'Home' }];
    const view = renderArea(<WindowsPage />, { act: answers({ 'apps.icons': {} }), topics: { windows: { rows } } });
    expect((await screen.findByRole('button', { name: /Home/ })).textContent).toMatch(/^N/);
    await act(async () => view.link.tell('windows', new VpcError('failed', 'The extension did not answer.')));
    expect(screen.getByRole('alert').textContent).toBe('The extension did not answer.Try again');
    expect(screen.getByText('Home')).toBeTruthy();
  });

  it('gives the arrangement its shape, so that stacked monitors are not squeezed', () => {
    const monitors = [monitor('DP-1', 'Upper', 0, true), monitor('DP-2', 'Lower', 0, false, { y: 1080 })];
    const view = render(<Arrangement items={draftOf(monitors)} monitors={monitors} layoutMode={1} onChange={() => {}} onOpen={() => {}} />);
    expect(Number((view.container.firstElementChild as HTMLElement).style.getPropertyValue('--ratio'))).toBeCloseTo(1920 / 2160);
  });

  it('names an app without the words that the PC cut off a long label', async () => {
    const name = 'A program whose maker gave it a name that goes on and on and on';
    const rows = [{ id: 'app.long.enable', label: `${name}: notifications`.slice(0, 74), kind: 'toggle', value: true }];
    renderArea(<NotificationsPage />, { act: (id) => (id === 'settings.list' ? rows : true) });
    expect(await screen.findByRole('button', { name: `${name}On` })).toBeTruthy();
  });

  it('offers to mirror only what can be mirrored, and says why otherwise', () => {
    const small = { mode: '800x600@60.000', modes: [{ id: '800x600@60.000', w: 800, h: 600, hz: 60, scales: [1] }] };
    const monitors = [monitor('DP-1', 'Big', 0, true), monitor('DP-2', 'Small', 1920, false, small)];
    renderArea(<MonitorSheet connector="DP-2" items={draftOf(monitors)} monitors={monitors} layoutMode={1} onChange={() => {}} onClose={() => {}} />);
    expect(screen.getByText('No other monitor shows a size that this one has.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /^Mirror/ })).toBeNull();
  });

  it('writes the state of the camera as a word', async () => {
    renderArea(<GuardPage />, { topics: { guard: GUARD } });
    expect(await screen.findByText('OK')).toBeTruthy();
  });
});

describe('his own list and the keys, between a write and the next reading', () => {
  const pause = () => act(() => new Promise((done) => { setTimeout(done, 300); }));      // a mark of the PC is read after 200 ms
  const changedAtThePc = async (view: ReturnType<typeof renderArea>, rev: string) => { await act(async () => view.link.tell('displays', { settings_rev: rev })); await pause(); };
  const yes = async () => { if (document.querySelector('dialog[open]:not([data-closing]) [data-answer]')) await sayYes(); await settle(); };

  it('builds the next shortcut list from the one just saved, until the PC is read again', async () => {
    const one = (name: string) => ({ name, command: `run-${name}`, binding: '' });
    let held = [one('first'), one('second'), one('third')];
    let broken = false;
    const view = renderArea(<KeyboardPage />, { topics: { displays: { settings_rev: '1' } }, act: (id, args) => {
      if (id === 'settings.list') { if (broken) throw new VpcError('failed', 'gsettings did not answer.'); return [{ id: 'custom', label: 'Your own shortcuts', kind: 'list', value: held }]; }
      if (id === 'settings.set') held = JSON.parse(args.value);
      return true;
    } });
    await screen.findByText('first');
    broken = true;                        // the reading after a write brings nothing: the slowest case of all
    for (const name of ['first', 'second']) { await press(`Remove ${name}`); await press('Remove'); await yes(); }
    expect(held.map(({ name }) => name)).toEqual(['third']);
    expect(screen.queryByText('second')).toBeNull();
    [broken, held] = [false, [one('made at the PC')]];
    await changedAtThePc(view, '2');
    expect(screen.getByText('made at the PC')).toBeTruthy();        // what the PC says counts again
    expect(screen.queryByText('third')).toBeNull();
  });

  it('follows the PC in an untouched sheet of a shortcut, and starts a begun change again when the PC changes the keys', async () => {
    let keys = ['<Super>q'];
    const view = renderArea(<KeyboardPage />, { topics: { displays: { settings_rev: '1' } }, act: (id) => (id === 'settings.list' ? [{ id: 'shortcuts.wm.close', label: 'Close window', kind: 'list', value: keys }] : true) });
    await press(/^Close window/);
    const shown = () => screen.getAllByRole('button', { name: /^Remove / }).map((button) => button.getAttribute('aria-label'));
    keys = ['<Alt>F4'];
    await changedAtThePc(view, '2');
    expect(shown()).toEqual([expect.stringContaining('F4')]);
    await press(/^Remove .*F4$/);
    expect(screen.getByText('Off: no keys run this.')).toBeTruthy();
    keys = ['<Control>w'];
    await changedAtThePc(view, '3');
    expect(screen.queryByText('Off: no keys run this.')).toBeNull();
    expect(shown()).toEqual([expect.stringMatching(/W$/)]);
  });
});
