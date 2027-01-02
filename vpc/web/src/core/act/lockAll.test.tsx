import { act, fireEvent, screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { onForgetTyped } from '../pin/forget.ts';
import { toasts } from '../state/overlays.ts';
import { askedText, renderArea, sayYes } from '../testing.tsx';
import { lockEverything } from './lockAll.ts';

const ask = async (system: 'linux' | 'windows', both = false) => {
  const { links } = renderArea(<div />, { system });
  if (!both) act(() => links.girni.set({ state: 'offline' }));
  let over!: Promise<void>;
  act(() => { over = lockEverything(); });
  const said = await askedText();
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Cancel' })); await over; });
  return said;
};

test('one that could not be locked is said first, with its name once, and then what is locked', async () => {
  const { links } = renderArea(<div />);
  const lock = async (msg: string | null) => {
    vi.spyOn(links.mercy, 'root').mockImplementation(async () => { if (msg) throw new VpcError('failed', msg); });
    let over!: Promise<void>;
    act(() => { over = lockEverything(); });
    await sayYes();
    await act(async () => { await over; });
    return toasts.get().at(-1);
  };
  expect(await lock('mercy does not answer.')).toMatchObject({ text: 'mercy was not locked. It does not answer. Locked: girni', kind: 'warn' });
  expect(await lock('Refused.')).toMatchObject({ text: 'mercy was not locked. Refused. Locked: girni', kind: 'warn' });
  expect(await lock(null)).toMatchObject({ text: 'Locked: mercy and girni', kind: 'info' });
});

test('once he has said yes to "Lock everything", a typed PIN that still waits is thrown away', async () => {
  renderArea(<div />);
  const forget = vi.fn();
  const done = onForgetTyped(forget);
  act(() => { void lockEverything(); });
  await askedText();
  expect(forget).not.toHaveBeenCalled();
  await sayYes();
  expect(forget).toHaveBeenCalledTimes(1);
  done();
});

test('"Lock everything" names the terminal in the words of the system', async () => {
  expect(await ask('linux')).toContain('Screens and terminal views end. Terminals and programs go on running.');
});

test('a Windows PC has PowerShell, not a terminal', async () => {
  expect(await ask('windows')).toContain('Screens and PowerShell views end. PowerShell and programs go on running.');
});

test('a Windows PC and a Linux PC are both named', async () => {
  expect(await ask('windows', true)).toContain('Screens and terminal and PowerShell views end. Terminals, PowerShell and programs go on running.');
});
