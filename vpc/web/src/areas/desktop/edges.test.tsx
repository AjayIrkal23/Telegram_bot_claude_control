import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderArea, sayYes } from '../../core/testing.tsx';
import { AppsPage } from './AppsPage.tsx';
import { ClipboardPage } from './ClipboardPage.tsx';
import { answers, APPS, PERMISSIONS, WINDOWS } from './fixtures.ts';
import { KeyboardPage } from './KeyboardPage.tsx';
import { accelerator, NONE } from './keys.ts';
import { NotificationsPage } from './NotificationsPage.tsx';
import { WindowsPage } from './WindowsPage.tsx';

const click = (element: HTMLElement) => act(async () => { fireEvent.click(element); });
const press = async (name: string | RegExp) => click(await screen.findByRole('button', { name }));
const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const ran = (link: { ran: { id: string; args: any }[] }, id: string) => link.ran.filter((r) => r.id === id);
const lock = (link: { set: (state: any) => void }) => act(async () => link.set({ unlocked: false, unlockedUntil: null }));
const apps = answers({ 'apps.icons': {}, 'apps.permissions': PERMISSIONS });

describe('a PC that locks while the page is open', () => {
  it('Windows hides the titles and offers the unlock', async () => {
    const { link } = renderArea(<WindowsPage />, { act: answers({ 'apps.icons': {} }), topics: { windows: WINDOWS } });
    await screen.findByText(/Draft/);
    await lock(link);
    expect(screen.queryByText(/Draft/)).toBeNull();
    expect(screen.getAllByText('mercy is locked.')).toHaveLength(1);
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('Apps says it once, in place of a list without a word', async () => {
    const { link } = renderArea(<AppsPage />, { act: apps, topics: { apps: APPS } });
    await screen.findByRole('button', { name: /Calculator/ });
    await lock(link);
    expect(screen.getAllByText('mercy is locked.')).toHaveLength(1);
    expect(screen.queryByRole('button', { name: /Calculator/ })).toBeNull();
  });

  it('Clipboard hides what it had read, and has it again after the unlock', async () => {
    const { link } = renderArea(<ClipboardPage />, { act: answers({ 'clip.get': { text: 'a secret' } }) });
    await press('Get from PC');
    await screen.findByText('a secret');
    await lock(link);
    expect(screen.queryByText('a secret')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Copy' })).toBeNull();
    await act(async () => { await link.unlock(); });
    expect(screen.getByText('a secret')).toBeTruthy();
  });
});

describe('what goes wrong on the way', () => {
  it('Apps says why the list could not be read again, beside what it has', async () => {
    const { link } = renderArea(<AppsPage />, { act: apps, topics: { apps: APPS } });
    await screen.findByRole('button', { name: /Calculator/ });
    await act(async () => link.tell('apps', new VpcError('failed', 'apps.py did not answer.')));
    expect(screen.getByRole('alert').textContent).toBe('apps.py did not answer.Try again');
    expect(screen.getByRole('button', { name: /Calculator/ })).toBeTruthy();
  });

  it('asks for the icons again that were lost with the connection', async () => {
    let gone = true;
    const picture = 'data:image/png;base64,AAAA';
    const { link, container } = renderArea(<AppsPage />, {
      topics: { apps: APPS },
      act: (id, args) => {
        if (id === 'apps.icons' && gone) throw new VpcError('offline', 'mercy is not connected.');
        return answers({ 'apps.icons': { 'org.gnome.Calculator.desktop': picture } })(id, args);
      },
    });
    await waitFor(() => expect(ran(link, 'apps.icons')).toHaveLength(1));
    await act(async () => link.set({ state: 'offline' }));
    gone = false;
    await act(async () => link.set({ state: 'ready' }));
    await waitFor(() => expect(container.querySelector(`img[src="${picture}"]`)).toBeTruthy());
  });

  it('two quick taps send one notification, one text and open one file', async () => {
    let answer = () => {};
    const slow = (id: string, args: any) => (['notify.send', 'clip.set', 'apps.launch'].includes(id)
      ? new Promise<boolean>((done) => { answer = () => done(true); }) : apps(id, args));
    const twice = async (button: string) => { await press(button); await press(button); await act(async () => answer()); };

    const first = renderArea(<NotificationsPage />, { act: slow });
    type('Title', 'Tea');
    await twice('Send');
    expect(ran(first.link, 'notify.send')).toHaveLength(1);
    await waitFor(() => expect((screen.getByLabelText('Title') as HTMLInputElement).value).toBe(''));
    first.unmount();

    const second = renderArea(<ClipboardPage />, { act: slow });
    type('Text for the clipboard', 'x');
    await twice('Send to PC');
    expect(ran(second.link, 'clip.set')).toHaveLength(1);
    second.unmount();

    const third = renderArea(<AppsPage />, { act: slow, topics: { apps: APPS } });
    await press(/^Calculator/);
    type('File or web address', '/home/x/notes.txt');
    await twice('Open this');
    expect(ran(third.link, 'apps.launch')).toHaveLength(1);
  });

  it('takes an address as a phone writes it, with a space at its end', async () => {
    const { link } = renderArea(<AppsPage />, { act: apps, topics: { apps: APPS } });
    await press(/^Calculator/);
    type('File or web address', ' https://example.org ');
    await press('Open in browser');
    await waitFor(() => expect(ran(link, 'apps.open')).toMatchObject([{ args: { target: 'https://example.org' } }]));
  });

  it('a sheet that closes does not show another title for a moment', async () => {
    renderArea(<WindowsPage />, { act: answers({ 'apps.icons': {} }), topics: { windows: WINDOWS } });
    await press(/Draft/);
    await click(screen.getAllByRole('button', { name: 'Close' })[0]);      // the cross; [Close] for the window stands below it
    expect(screen.queryByRole('heading', { name: 'Window' })).toBeNull();
  });
});

describe('the keys of a shortcut', () => {
  it('refuses what he types with, unless Super, Ctrl or Alt is held, as GNOME does', () => {
    for (const key of ['q', '5', 'space', 'Return', 'Page_Up', ',']) {
      expect(accelerator(NONE, key), key).toBeNull();
      expect(accelerator({ ...NONE, shift: true }, key), key).toBeNull();
      expect(accelerator({ ...NONE, alt: true }, key), key).toMatch(/^<Alt>/);
    }
    expect(accelerator(NONE, 'F4')).toBe('F4');
    expect(accelerator(NONE, 'Print')).toBe('Print');
  });

  it('knows a sign by the name that GNOME has for it', () => {
    expect(accelerator({ ...NONE, superKey: true }, '.')).toBe('<Super>period');
    expect(accelerator({ ...NONE, ctrl: true }, '/')).toBe('<Control>slash');
  });

  it('says why a letter alone is not taken', async () => {
    renderArea(<KeyboardPage />, { act: answers() });
    await press(/^Close window/);
    type('Key', 'w');
    expect((screen.getByRole('button', { name: 'Add keys' }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByRole('status').textContent).toBe('Hold Super, Ctrl or Alt with it: alone, this key could not be typed at mercy any more.');
    await press('Ctrl');
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('saves the keys that he chose without a tap on "Add keys"', async () => {
    const { link } = renderArea(<KeyboardPage />, { act: answers() });
    await press(/^Close window/);
    await press('Ctrl');
    type('Key', 'w');
    await press('Save');
    expect(screen.getByText('Ctrl + W')).toBeTruthy();                // in the list, before he says yes
    await press('Yes, change it on mercy');
    await waitFor(() => expect(ran(link, 'settings.set')).toHaveLength(1));
    expect(ran(link, 'settings.set')[0].args.value).toBe('["<Super>q","<Control>w"]');
  });

  it('does the same for a shortcut of his own, and forgets them when he cancels', async () => {
    const { link } = renderArea(<KeyboardPage />, { act: answers() });
    const keys = async () => { type('Name', 'Files'); type('Command', 'nautilus'); };
    await press('Add');
    await keys();
    await press('Super');
    type('Key', 'x');
    await press('Cancel');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    await press('Add');
    await keys();
    await press('Super');
    type('Key', 'e');
    await press('Save');
    await waitFor(() => expect(ran(link, 'settings.set')).toHaveLength(1));
    expect(JSON.parse(ran(link, 'settings.set')[0].args.value)[1]).toEqual({ name: 'Files', command: 'nautilus', binding: '<Super>e' });
  });
});

it('a shortcut is still put back to its default after a question', async () => {
  const { link } = renderArea(<KeyboardPage />, { act: answers() });
  await press(/^Close window/);
  await press('Reset');
  await sayYes();
  await waitFor(() => expect(ran(link, 'settings.reset')).toMatchObject([{ args: { id: 'shortcuts.wm.close' } }]));
});
