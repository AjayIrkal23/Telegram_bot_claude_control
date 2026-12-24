import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { KeyRow, VirtualList } from './Lists.tsx';

const items = Array.from({ length: 5000 }, (_, i) => `row ${i}`);
const list = () => render(<VirtualList items={items} rowHeight={40} label="Log" keyOf={(item) => item} render={(item) => item} />);
const drawn = () => screen.getAllByRole('listitem').map((row) => row.textContent);

afterEach(() => { document.documentElement.style.fontSize = ''; });

test('of thousands of rows only those in view are drawn', () => {
  list();
  expect(drawn()[0]).toBe('row 0');
  expect(drawn().length).toBeLessThan(40);
  const box = screen.getByRole('list');
  box.scrollTop = 100_000;
  fireEvent.scroll(box);
  expect(drawn()).toContain('row 2500');
  expect(drawn()).not.toContain('row 0');
});

test('a change of its size that is reported after the list has gone does nothing', () => {
  let report = () => {};
  vi.stubGlobal('ResizeObserver', class {
    constructor(run: () => void) { report = run; }
    observe() {}
    disconnect() {}
  });
  list().unmount();
  expect(report).not.toThrow();
  vi.unstubAllGlobals();
});

test('with a larger font the rows are higher, so that nothing is cut off', () => {
  document.documentElement.style.fontSize = '20px';
  list();
  expect(screen.getAllByRole('listitem')[1].style.height).toBe('50px');
  expect((screen.getByRole('list').firstChild as HTMLElement).style.height).toBe('250000px');
});

test('a key does its work once for each tap, and the row may be wider than the phone', () => {
  const pressed = vi.fn();
  render(<KeyRow keys={[{ id: 'esc', label: 'Esc' }, { id: 'up', label: 'Up', repeat: true }]} onKey={pressed} />);
  const [esc, up] = screen.getAllByRole('button');
  fireEvent.pointerDown(esc);
  fireEvent.pointerUp(esc);
  fireEvent.click(esc, { detail: 1 });
  fireEvent.pointerDown(up);
  fireEvent.pointerUp(up);
  fireEvent.click(up, { detail: 1 });
  expect(pressed.mock.calls).toEqual([['esc'], ['up']]);
  expect(screen.getByRole('toolbar').hasAttribute('data-sideways')).toBe(true);
});
