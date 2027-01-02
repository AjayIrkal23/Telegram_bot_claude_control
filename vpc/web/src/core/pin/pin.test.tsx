import { act, fireEvent, render, screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { useLink } from '../state/hooks.ts';
import { setActive } from '../state/visible.ts';
import { renderArea } from '../testing.tsx';
import { PinPad } from './PinPad.tsx';
import { ProofSheet } from './ProofSheet.tsx';

const text = (bytes: Uint8Array) => new TextDecoder().decode(bytes);
const typed = () => screen.getByRole('status').getAttribute('aria-label');
const tap = (...names: string[]) => names.forEach((name) => fireEvent.click(screen.getByRole('button', { name })));

test('what is typed is only counted on the page, and is gone from the pad once it was handed over', () => {
  const got: string[] = [];
  const { container } = render(<PinPad submit="Unlock" onSubmit={(pin) => got.push(text(pin))} />);
  tap('2', '4', '6');
  fireEvent.keyDown(window, { key: '8' });
  expect(typed()).toBe('4 characters typed');
  expect(container.querySelector('input')).toBeNull();              // no field that a keyboard, a browser or a password manager reads
  expect(container.textContent).not.toContain('2468');
  fireEvent.keyDown(window, { key: 'Enter' });
  expect(got).toEqual(['2468']);
  expect(typed()).toBe('0 characters typed');
  fireEvent.keyDown(window, { key: 'Enter' });
  expect(got).toHaveLength(1);
});

test('a half typed PIN is gone when the app is hidden', () => {
  const submit = vi.fn();
  render(<PinPad submit="Unlock" onSubmit={submit} />);
  tap('1', '2', '3');
  act(() => setActive(false));
  act(() => setActive(true));
  expect(typed()).toBe('0 characters typed');
  fireEvent.keyDown(window, { key: 'Enter' });
  expect(submit).not.toHaveBeenCalled();
});

test('letters, capitals and signs', () => {
  const got: string[] = [];
  render(<PinPad submit="Unlock" onSubmit={(pin) => got.push(text(pin))} />);
  tap('abc', 'a', 'Capital letter', 'B', 'c', '#+=', '&', '123', '7', 'Delete the last character', 'Unlock');
  expect(got).toEqual(['aBc&']);
});

test('every character that a PIN may have can be tapped', () => {
  const keys = new Set<string>();
  render(<PinPad submit="Unlock" onSubmit={() => {}} />);
  const collect = () => screen.getAllByRole('button').forEach((button) => keys.add(button.textContent || button.getAttribute('aria-label')!));
  tap('abc');
  collect();
  tap('Capital letter');
  collect();
  tap('#+=');
  collect();
  tap('123');
  collect();
  const printable = Array.from({ length: 94 }, (_, i) => String.fromCharCode(33 + i));
  expect(printable.filter((char) => !keys.has(char))).toEqual([]);
  tap('abc', 'Space', 'Delete the last character');
  expect(typed()).toBe('0 characters typed');
});

test('a space is typed with its key', () => {
  const got: string[] = [];
  render(<PinPad submit="Unlock" onSubmit={(pin) => got.push(text(pin))} />);
  tap('abc', 'a', 'Space', 'b', 'Unlock');
  expect(got).toEqual(['a b']);
});

test('of two pads on top of each other only the newest takes what the keyboard types', () => {
  const under = vi.fn();
  const over = vi.fn();
  render(<><PinPad submit="Confirm" onSubmit={under} /><PinPad submit="Unlock" onSubmit={over} /></>);
  fireEvent.keyDown(window, { key: '1' });
  fireEvent.keyDown(window, { key: 'Enter' });
  expect(over).toHaveBeenCalledOnce();
  expect(under).not.toHaveBeenCalled();
});

test('Enter sends the PIN also after its digits were clicked with the mouse', () => {
  render(<PinPad submit="Unlock" onSubmit={() => {}} />);
  // A button that took the focus would get the Enter, and type its digit once more.
  expect(fireEvent.mouseDown(screen.getByRole('button', { name: '7' }))).toBe(false);
});

test('a sign that a keyboard makes with AltGr is typed, a shortcut is not', () => {
  const got: string[] = [];
  render(<PinPad submit="Unlock" onSubmit={(pin) => got.push(text(pin))} />);
  fireEvent.keyDown(window, { key: 'a' });
  fireEvent.keyDown(window, { key: '@', ctrlKey: true, altKey: true, modifierAltGraph: true });
  fireEvent.keyDown(window, { key: 'c', ctrlKey: true });
  fireEvent.keyDown(window, { key: 'Enter' });
  expect(got).toEqual(['a@']);
});

test('the question over the PIN does not break a name at its hyphen', () => {
  function Asked() {
    return <ProofSheet open link={useLink()!} title="Stop ppl-backend on girni?" lead="" submit="Stop" onProof={async () => {}} onError={() => {}} onClose={() => {}} />;
  }
  renderArea(<Asked />);
  expect(screen.getByRole('heading').textContent).toBe('Stop ppl-\u2060backend on girni?');
});

test('while the PC checks, nothing more is typed or sent', () => {
  const submit = vi.fn();
  render(<PinPad submit="Unlock" busy onSubmit={submit} />);
  fireEvent.keyDown(window, { key: '1' });
  fireEvent.keyDown(window, { key: 'Enter' });
  expect(typed()).toBe('0 characters typed');
  expect(submit).not.toHaveBeenCalled();
});
