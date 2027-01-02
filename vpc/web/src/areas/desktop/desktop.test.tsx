import { act, cleanup, fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { holdToConfirm, renderArea, sayYes, typePin } from '../../core/testing.tsx';
import { QuickGrid } from '../../core/index.ts';
import { ClipboardPage } from './ClipboardPage.tsx';
import { FreshRows, useRowList } from './FreshRows.tsx';
import { answers, APPS, DISPLAYS, GUARD, PERMISSIONS, ROWS, WINDOWS } from './fixtures.ts';
import { AppsPage } from './AppsPage.tsx';
import { GuardPage } from './GuardPage.tsx';
import areas from './index.tsx';
import { KeyboardPage } from './KeyboardPage.tsx';
import { accelerator, keysText, NONE } from './keys.ts';
import { NotificationsPage } from './NotificationsPage.tsx';
import { WindowsPage } from './WindowsPage.tsx';

const click = (element: HTMLElement) => act(async () => { fireEvent.click(element); });
const press = async (name: string | RegExp) => click(await screen.findByRole('button', { name }));
const ran = (link: { ran: { id: string; args: any }[] }, id: string) => link.ran.filter((r) => r.id === id);
const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

describe('the areas', () => {
  it('has the pages of contracts 17 in their groups', () => {
    const groups = Object.fromEntries(areas.map((a) => [a.id, a.group]));
    expect(groups).toEqual({
      displays: 'devices', mouse: 'devices', keyboard: 'devices', datetime: 'system', region: 'system', about: 'system',
      appearance: 'desktop', dock: 'desktop', multitasking: 'desktop', notifications: 'desktop', search: 'desktop', apps: 'desktop',
      windows: 'desktop', clipboard: 'desktop', accessibility: 'desktop', privacy: 'desktop', sharing: 'desktop', color: 'desktop',
      accounts: 'desktop', guard: 'desktop',
    });
    expect(areas.find((a) => a.id === 'guard')!.needs).toEqual(['face_guard']);
    expect(areas.every((a) => a.tab === 'settings' && a.search![0].words)).toBe(true);
  });

  it('has Night light at 40 and Do not disturb at 50, neither on Home', () => {
    const quick = areas.flatMap((a) => a.quick ?? []);
    expect(quick.map((q) => [q.order, q.home])).toEqual([[40, undefined], [50, undefined]]);
  });

  it('every page draws', async () => {
    for (const area of areas) {
      renderArea(<area.Page rest={[]} />, { act: answers({ 'apps.icons': {} }), topics: { displays: DISPLAYS, apps: APPS, windows: WINDOWS, guard: GUARD } });
      expect((await screen.findByRole('heading', { level: 1 })).textContent).toBe(area.title);
      cleanup();
    }
  });
});

describe('the quick switches', () => {
  it('shows the state of the PC and writes the other one', async () => {
    const view = renderArea(<QuickGrid where="overview" />, { areas, topics: { displays: { ...DISPLAYS, night: false, dnd: true } } });
    await click(await screen.findByRole('button', { name: /^Night lightOff/ }));
    await waitFor(() => expect(ran(view.link, 'settings.set')).toMatchObject([{ args: { id: 'night.on', value: 'true' } }]));
    await click(screen.getByRole('button', { name: /^Do not disturbOn/ }));
    await waitFor(() => expect(ran(view.link, 'settings.set').at(-1)).toMatchObject({ args: { id: 'dnd', value: 'false' } }));
  });

  it('does not switch what it has not read, it opens the page', async () => {
    const view = renderArea(<QuickGrid where="overview" />, { areas, topics: {} });
    await click(await screen.findByRole('button', { name: /^Night light$/ }));
    expect(ran(view.link, 'settings.set')).toEqual([]);
  });
});

describe('rows that follow the PC', () => {
  it('asks for them once when the page opens and once for each change', async () => {
    let dnd = false;
    const Listed = () => <p>{useRowList('notifications').rows?.length ?? 0} listed</p>;
    const view = renderArea(<><FreshRows panel="notifications" ids={['dnd']} /><Listed /></>,
      { act: (id) => (id === 'settings.list' ? [{ id: 'dnd', label: 'Do not disturb', kind: 'toggle', value: dnd }] : true), topics: { displays: DISPLAYS } });
    const toggle = () => screen.getByRole('switch', { name: 'Do not disturb' }).getAttribute('aria-checked');
    const settle = () => act(() => new Promise((done) => { setTimeout(done, 300); }));
    const reads = () => ran(view.link, 'settings.list').length;
    await screen.findByRole('switch', { name: 'Do not disturb' });
    await screen.findByText('1 listed');
    await settle();
    expect(reads()).toBe(2);                       // the rows and the list, each once
    dnd = true;                                   // changed at the PC
    await act(async () => view.link.tell('displays', { ...DISPLAYS, settings_rev: 'b' }));
    await waitFor(() => expect(toggle()).toBe('true'));
    await settle();
    expect(screen.getAllByRole('switch', { name: 'Do not disturb' })).toHaveLength(1);
    expect(reads()).toBe(4);
    await act(async () => view.link.tell('displays', { ...DISPLAYS, settings_rev: 'b' }));
    await settle();
    expect(reads()).toBe(4);
  });
});

describe('the page Keyboard', () => {
  it('names the keys with the word of the system for Super', () => {
    expect(keysText('<Super><Shift>q', 'Super')).toBe('Super + Shift + Q');
    expect(keysText('<Control><Alt>Page_Up', 'Super')).toBe('Ctrl + Alt + Page Up');
    expect(keysText('', 'Super')).toBe('Off');
    expect(accelerator({ ...NONE, superKey: true, shift: true }, 'F4')).toBe('<Super><Shift>F4');
    expect(accelerator(NONE, 'a b; rm')).toBeNull();
  });

  it('says Windows, not Super, on a PC with Windows', async () => {
    renderArea(<KeyboardPage />, { act: answers(), system: 'windows' });
    expect(await screen.findByText('Windows + Q')).toBeTruthy();
    expect(screen.getByText('Windows + C')).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/Super/);
  });

  it('adds keys to a shortcut and writes it after he says yes', async () => {
    const view = renderArea(<KeyboardPage />, { act: answers() });
    await press(/^Close window/);
    await press('Ctrl');
    type('Key', 'w');
    await press('Add keys');
    await press('Save');
    expect(ran(view.link, 'settings.set')).toEqual([]);
    await press('Yes, change it on mercy');
    await waitFor(() => expect(ran(view.link, 'settings.set')).toMatchObject([{ args: { id: 'shortcuts.wm.close', value: '["<Super>q","<Control>w"]' } }]));
  });

  it('adds his own shortcut and finds one by its words', async () => {
    const view = renderArea(<KeyboardPage />, { act: answers() });
    await press('Add');
    type('Name', 'Files');
    type('Command', 'nautilus');
    await press('Super');                           // "e" alone is refused: nobody could type it at the PC any more
    type('Key', 'e');
    await press('Add keys');
    await press('Save');
    await waitFor(() => expect(ran(view.link, 'settings.set')).toHaveLength(1));
    expect(JSON.parse(ran(view.link, 'settings.set')[0].args.value)).toEqual([
      { name: 'Calc', command: 'gnome-calculator', binding: '<Super>c' }, { name: 'Files', command: 'nautilus', binding: '<Super>e' }]);
    type('Find a shortcut', 'overview');
    expect(screen.queryByText('Close window')).toBeNull();
    expect(screen.getByText('Show the overview')).toBeTruthy();
  });
});

describe('the page Notifications', () => {
  it('sends one to the PC and opens the switches of an app', async () => {
    const view = renderArea(<NotificationsPage />, { act: answers() });
    type('Title', 'Tea');
    type('Text', 'is ready');
    await press('Send');
    await waitFor(() => expect(ran(view.link, 'notify.send')).toMatchObject([{ args: { title: 'Tea', text: 'is ready' } }]));
    await press(/^Files/);
    expect(await screen.findByRole('switch', { name: 'Files: sound' })).toBeTruthy();
    expect(screen.getByText(/Chosen on that phone, under This app/)).toBeTruthy();
  });
});

describe('the page Apps', () => {
  const show = (act_ = answers({ 'apps.icons': {}, 'apps.permissions': PERMISSIONS })) => renderArea(<AppsPage />, { act: act_, topics: { apps: APPS } });

  it('lists the apps, those that run marked, and finds by name', async () => {
    show();
    expect(await screen.findByRole('button', { name: /CalculatorRunning/ })).toBeTruthy();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'fire' } });
    expect(screen.queryByRole('button', { name: /Calculator/ })).toBeNull();
  });

  it('opens, makes default, and changes a permission and a plug with their own actions', async () => {
    const view = show();
    await press(/^Firefox/);
    await press('Open');
    await click(await screen.findByRole('switch', { name: 'Camera' }));
    await sayYes();
    await waitFor(() => expect(ran(view.link, 'apps.permission')).toMatchObject([{ args: { app: 'snap.firefox', table: 'devices', id: 'camera', allow: false } }]));
    await click(screen.getByRole('switch', { name: 'removable-media' }));
    await sayYes();
    await waitFor(() => expect(ran(view.link, 'apps.snap_connect')).toMatchObject([{ args: { snap: 'firefox', plug: 'removable-media', on: true }, signed: true }]));
    expect(ran(view.link, 'apps.launch')).toMatchObject([{ args: { id: 'firefox_firefox.desktop' } }]);
    expect(screen.getByText('Default for web browser')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Make default' })).toBeNull();      // it is the default already
  });

  it('opens a file or a web address with it', async () => {
    const view = show();
    await press(/^Calculator/);
    type('File or web address', '/home/x/notes.txt');
    await press('Open this');
    type('File or web address', 'https://example.org');
    await press('Open in browser');                 // Calculator is not the browser, and only the browser gets an address
    await waitFor(() => expect(ran(view.link, 'apps.open')).toMatchObject([{ args: { target: 'https://example.org' } }]));
    expect(ran(view.link, 'apps.launch')).toMatchObject([{ args: { id: 'org.gnome.Calculator.desktop', paths: ['/home/x/notes.txt'] } }]);
  });
});

describe('the page Windows', () => {
  it('shows a title as text, and force quits only after holding', async () => {
    const view = renderArea(<WindowsPage />, { act: answers({ 'apps.icons': {} }), topics: { windows: WINDOWS } });
    await press(/Draft/);
    expect(document.querySelector('img[onerror]')).toBeNull();
    await press('Force quit');
    await holdToConfirm();
    await waitFor(() => expect(ran(view.link, 'windows.force_quit')).toMatchObject([{ args: { id: 11 } }]));
  });

  it('says when a PC can list its windows', async () => {
    renderArea(<WindowsPage />, { topics: { windows: { rows: [], reason: 'This comes after the next log-out at mercy.' } } });
    expect(await screen.findByText('This comes after the next log-out at mercy.')).toBeTruthy();
  });
});

describe('the page Clipboard', () => {
  it('reads on request, copies, and sends', async () => {
    const write = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: write }, configurable: true });
    const view = renderArea(<ClipboardPage />, { act: answers({ 'clip.get': { text: 'from <the> PC' } }) });
    expect(ran(view.link, 'clip.get')).toEqual([]);
    await press('Get from PC');
    expect(await screen.findByText('from <the> PC')).toBeTruthy();
    await press('Copy');
    expect(write).toHaveBeenCalledWith('from <the> PC');
    type('Text for the clipboard', 'to the PC');
    await press('Send to PC');
    await waitFor(() => expect(ran(view.link, 'clip.set')).toMatchObject([{ args: { text: 'to the PC' } }]));
  });

  it('waits for the next login where the extension is not there', async () => {
    renderArea(<ClipboardPage />, { caps: { extension: false, mutter: true } });
    expect(await screen.findByText('This comes after the next log-out at mercy.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Get from PC' })).toBeNull();
  });
});

describe('the page Face Guard', () => {
  it('shows what the daemon sees and unlocks only with the held button and the PIN', async () => {
    const view = renderArea(<GuardPage />, { topics: { guard: GUARD } });
    expect(await screen.findByText('Locked')).toBeTruthy();
    expect(screen.getByText('ajay (0.91)')).toBeTruthy();
    await press('Lock the screen');
    expect(ran(view.link, 'guard.lock')).toHaveLength(1);
    await press('Unlock the screen');
    await holdToConfirm();
    await typePin();
    await waitFor(() => expect(ran(view.link, 'guard.unlock')).toMatchObject([{ signed: true }]));
  });
});

it('the shortcut rows of the fixtures are those of the panel', () => {
  expect(ROWS.keyboard.filter((r) => r.id.startsWith('shortcuts.'))).toHaveLength(2);
});
