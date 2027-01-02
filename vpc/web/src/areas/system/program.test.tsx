import { act, fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { ProgramSheet } from './ProgramSheet.tsx';

const plan = (over: object = {}) => ({ install: [], upgrade: [], remove: [], ...over });
const show = (op: 'install' | 'remove', simulate: (args: any) => unknown) =>
  renderArea(<ProgramSheet op={op} onClose={() => {}} />, { act: (id, args) => (id === 'pkg.simulate' ? simulate(args) : true) });
const press = (name: string | RegExp) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });
const type = (value: string) => fireEvent.change(screen.getByLabelText('Name of the program'), { target: { value } });
const button = (name: string) => screen.queryByRole('button', { name });

describe('install or remove a program', () => {
  it('another name in the field takes away what was found for the last one', async () => {
    show('install', ({ names }) => plan({ install: names }));
    type('cowsay');
    await press('Check');
    expect(await screen.findByRole('button', { name: 'Install cowsay' })).toBeTruthy();
    type('htop');
    expect(button('Install cowsay')).toBeNull();
    expect(screen.queryByText('Installed (1)')).toBeNull();
    type('cowsay');                                              // the same again can be checked again
    await press('Check');
    expect(await screen.findByRole('button', { name: 'Install cowsay' })).toBeTruthy();
  });

  it('an answer for a name that no longer stands there is dropped, and so is one for apt under Snap', async () => {
    const answers: ((found: object) => void)[] = [];
    show('install', () => new Promise((done) => { answers.push(done); }));
    type('cowsay');
    await press('Check');
    type('htop');
    await act(async () => answers[0](plan({ install: ['cowsay'] })));
    expect(button('Install cowsay')).toBeNull();
    expect((screen.getByLabelText('Name of the program') as HTMLInputElement).value).toBe('htop');
    await press('Check');
    fireEvent.click(screen.getByRole('tab', { name: 'Snap' }));
    await act(async () => answers[1](plan({ install: ['htop'] })));
    expect(button('Install htop')).toBeNull();
  });

  it('asks for each name once, in small letters', async () => {
    const view = show('install', ({ names }) => plan({ install: names }));
    type('Htop, htop vim');
    await press('Check');
    expect(await screen.findByRole('button', { name: 'Install 2 programs' })).toBeTruthy();
    expect(view.link.ran[0].args).toEqual({ op: 'install', names: ['htop', 'vim'] });
  });

  it.each([['install', 'they are installed already.'], ['remove', 'they are not installed.']] as const)('of two programs to %s it says they', async (op, words) => {
    show(op, () => plan());
    type('htop vim');
    await press('Check');
    expect(await screen.findByText(`Nothing would change: ${words}`)).toBeTruthy();
  });

  it('a snap is removed with a red button that names it, and with Enter', async () => {
    const view = show('remove', () => plan());
    fireEvent.click(screen.getByRole('tab', { name: 'Snap' }));
    type('code');
    const red = await screen.findByRole('button', { name: 'Remove code' });
    expect([red.getAttribute('data-kind'), button('Remove')]).toEqual(['danger', null]);
    await act(async () => { fireEvent.submit(screen.getByLabelText('Name of the program').closest('form')!); });
    expect(await screen.findByRole('button', { name: /^Hold/ })).toBeTruthy();
    expect(view.link.ran).toEqual([]);
  });

  it('refuses what is no name of a snap before he holds the button', async () => {
    const view = show('install', () => plan());
    fireEvent.click(screen.getByRole('tab', { name: 'Snap' }));
    for (const wrong of ['1234', 'code_', '-code', 'a'.repeat(61)]) {
      type(wrong);
      await press('Install');
      expect(await screen.findByText('That is no name of a snap.')).toBeTruthy();
    }
    expect(view.link.ran).toEqual([]);
    type('code');
    await press('Install');
    expect(await screen.findByRole('button', { name: /^Hold/ })).toBeTruthy();
    await vi.waitFor(() => expect(screen.queryByText('That is no name of a snap.')).toBeNull());
  });
});
