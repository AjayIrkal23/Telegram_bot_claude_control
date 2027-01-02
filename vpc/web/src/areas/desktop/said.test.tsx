// What a page of the desktop offers and says: nothing that its PC cannot do, grey while it does not answer, and questions in words.
import { act, cleanup, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, inject, it } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { askedText, renderApp, renderArea, type RenderAreaOptions } from '../../core/testing.tsx';
import { AppsPage } from './AppsPage.tsx';
import { ClipboardPage } from './ClipboardPage.tsx';
import { DisplaysPage } from './DisplaysPage.tsx';
import { answers, GUARD, monitor } from './fixtures.ts';
import { GuardPage } from './GuardPage.tsx';
import areas from './index.tsx';
import { KeyboardPage } from './KeyboardPage.tsx';

afterEach(cleanup);

const click = (element: HTMLElement) => act(async () => { fireEvent.click(element); });
const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name });
const press = async (name: string | RegExp) => click(await screen.findByRole('button', { name }));
const pageOf = (id: string) => areas.find((one) => one.id === id)!.Page;
const away = (link: { set: (state: any) => void }) => act(async () => link.set({ state: 'offline' }));
const guard = (options: RenderAreaOptions = {}) => renderArea(<GuardPage />, { act: answers(), topics: { guard: GUARD }, ...options });

describe('a PC without a desktop', () => {
  // Online accounts belong to a desktop and Face Guard locks a screen: the agent names neither page there (`handshake.py`).
  it.each(['accounts', 'guard'])('has no page "%s", and says why at its address', async (page) => {
    const { pages, desktop } = inject('registry');
    renderApp(['mercy', 'settings', page], { areas, caps: { gnome: false, face_guard: true }, pages: pages.filter((one) => !desktop.includes(one)), act: answers() });
    expect(await screen.findByText('mercy has no desktop.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /the screen$|live screen$/ })).toBeNull();
  });
});

describe('while the PC does not answer, or is locked', () => {
  it('Face Guard keeps its keys grey', async () => {
    const { link } = guard();
    await screen.findByText('Camera');
    await away(link);
    expect(button('Lock the screen').disabled).toBe(true);
    expect(button('Unlock the screen').disabled).toBe(true);
  });

  it('a field of a settings row takes nothing', async () => {
    const Page = pageOf('datetime');
    const { link } = renderArea(<Page rest={[]} />, { act: () => [{ id: 'timezone', label: 'Time zone', kind: 'text', value: 'Asia/Kolkata' }] });
    const field = await screen.findByLabelText('Time zone');
    expect(field.matches(':disabled')).toBe(false);
    await away(link);
    expect(screen.getByLabelText('Time zone').matches(':disabled')).toBe(true);
  });

  it('the keys of the keyboard and of the clipboard are grey', async () => {
    const keyboard = renderArea(<KeyboardPage />, { act: answers() });
    await screen.findByRole('button', { name: 'Add' });
    await away(keyboard.link);
    expect(button('Add').disabled).toBe(true);
    expect(button('Remove Calc').disabled).toBe(true);
    cleanup();
    const clipboard = renderArea(<ClipboardPage />, { act: answers() });
    await away(clipboard.link);
    expect(button('Get from PC').disabled).toBe(true);
  });

  it('the apps of a locked PC have no field to search them', () => {
    renderArea(<AppsPage />, { unlocked: false, act: answers(), topics: { apps: new VpcError('locked', 'mercy is locked.') } });
    expect(screen.queryByPlaceholderText('Find an app')).toBeNull();
    expect(screen.getByText('mercy is locked.')).toBeTruthy();
  });

  it('the clipboard of a locked PC says that it is locked', () => {
    renderArea(<ClipboardPage />, { unlocked: false, act: answers() });
    expect(screen.getByText('mercy is locked.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Get from PC' })).toBeNull();
  });

  it('"Try again" works until the PC has answered, also with the same error', async () => {
    let answer: unknown = GUARD;
    const { link } = guard({ topics: { guard: () => answer } });
    await screen.findByText('Camera');
    answer = new VpcError('failed', 'The camera of mercy did not answer.');
    await act(async () => link.readAnew());
    answer = undefined;                                             // asked, and nothing has come yet
    await press('Try again');
    expect(button('Try again').getAttribute('aria-busy')).toBe('true');
    expect(screen.getByRole('alert').textContent).toContain('The camera of mercy did not answer.');
    answer = new VpcError('failed', 'The camera of mercy did not answer.');
    await act(async () => link.readAnew());
    await waitFor(() => expect(button('Try again').getAttribute('aria-busy')).toBeNull());
  });
});

describe('the questions of the shortcuts', () => {
  const chosen = async (shortcut: RegExp, key: string) => {
    renderArea(<KeyboardPage />, { act: answers() });
    await press(shortcut);
    await press('Super');
    fireEvent.change(screen.getByLabelText('Key'), { target: { value: key } });
    await press('Save');
  };

  it('says what changes, and what has the keys already', async () => {
    await chosen(/^Show the overview/, 'c');
    expect(screen.getByRole('status').textContent).toBe('This adds Super + C on mercy. Super + C is used by “Calc” already.');
  });

  it('names the shortcut of GNOME that has them', async () => {
    await chosen(/^Show the overview/, 'q');
    expect(screen.getByRole('status').textContent).toContain('Super + Q is used by “Close window” already.');
  });

  it('asks about the default in a few words', async () => {
    renderArea(<KeyboardPage />, { act: answers() });
    await press(/^Close window/);
    await press('Reset');
    expect(await askedText()).toBe('Reset this shortcut on mercy? Close window: its keys go back to the default.');
  });

  it('names the PC where it takes a shortcut of his own away', async () => {
    renderArea(<KeyboardPage />, { act: answers() });
    await press('Remove Calc');
    expect(screen.getByRole('heading', { name: 'Remove this shortcut on mercy?' })).toBeTruthy();
  });
});

describe('monitors that read alike', () => {
  const show = () => renderArea(<DisplaysPage />, {
    act: answers({ 'settings.list': [] }),
    topics: { displays: { serial: 1, layout_mode: 1, monitors: [monitor('DP-1', 'Samsung', 0, true), monitor('DP-2', 'Samsung', 1920)] } },
  });

  it('are told apart by their connector', async () => {
    show();
    expect(await screen.findByRole('button', { name: /^Samsung \(DP-1\)/ })).toBeTruthy();
    expect(screen.getByRole('button', { name: /^Samsung DP-2$/ })).toBeTruthy();
  });

  it('the one that is dragged lies above the others', async () => {
    show();
    const box = await screen.findByRole('button', { name: /^Samsung DP-2$/ });
    await act(async () => { fireEvent.pointerDown(box, { clientX: 0, clientY: 0, pointerId: 1 }); });
    await act(async () => { fireEvent.pointerMove(box, { clientX: 40, clientY: 10, pointerId: 1 }); });
    expect(box.style.zIndex).toBe('1');
  });
});
