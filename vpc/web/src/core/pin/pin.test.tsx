import { act, fireEvent, render, screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { setActive } from '../state/visible.ts';
import { PinPad } from './PinPad.tsx';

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

test('while the PC checks, nothing more is typed or sent', () => {
  const submit = vi.fn();
  render(<PinPad submit="Unlock" busy onSubmit={submit} />);
  fireEvent.keyDown(window, { key: '1' });
  fireEvent.keyDown(window, { key: 'Enter' });
  expect(typed()).toBe('0 characters typed');
  expect(submit).not.toHaveBeenCalled();
});
