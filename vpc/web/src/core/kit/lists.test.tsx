import { act, fireEvent, render, screen } from '@testing-library/react';
import qrcode from 'qrcode-generator';
import { afterEach, expect, test, vi } from 'vitest';
import { KeyRow, QrCode, VirtualList } from './Lists.tsx';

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

test('a log that has rows when it appears stands at its end', () => {
  vi.spyOn(Element.prototype, 'scrollHeight', 'get').mockReturnValue(200_000);
  vi.spyOn(Element.prototype, 'clientHeight', 'get').mockReturnValue(600);
  render(<VirtualList follow items={items} rowHeight={40} label="Log" keyOf={(item) => item} render={(item) => item} />);
  expect(screen.getByRole('list').scrollTop).toBe(200_000);
  vi.restoreAllMocks();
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

test('a log goes on standing at its end when its box gets lower, unless he has scrolled up', () => {
  let report = () => {};
  vi.stubGlobal('ResizeObserver', class {
    constructor(run: () => void) { report = run; }
    observe() {}
    disconnect() {}
  });
  let height = 600;
  vi.spyOn(Element.prototype, 'scrollHeight', 'get').mockReturnValue(200_000);
  vi.spyOn(Element.prototype, 'clientHeight', 'get').mockImplementation(() => height);
  render(<VirtualList follow items={items} rowHeight={40} label="Log" keyOf={(item) => item} render={(item) => item} />);
  const box = screen.getByRole('list');
  box.scrollTop = 199_400;                     // the end of it, as a browser says it
  fireEvent.scroll(box);
  height = 300;                                // the keyboard opens
  act(report);
  expect(box.scrollTop).toBe(200_000);
  box.scrollTop = 1000;
  fireEvent.scroll(box);
  height = 200;
  act(report);
  expect(box.scrollTop).toBe(1000);
  vi.restoreAllMocks();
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

test('of two arrows that are held at once none goes on after both are let go', () => {
  vi.useFakeTimers();
  const pressed = vi.fn();
  render(<KeyRow keys={[{ id: 'up', label: 'Up', repeat: true }, { id: 'left', label: 'Left', repeat: true }]} onKey={pressed} />);
  const [up, left] = screen.getAllByRole('button');
  fireEvent.pointerDown(up);
  fireEvent.pointerDown(left);
  fireEvent.pointerUp(up);
  fireEvent.pointerUp(left);
  vi.advanceTimersByTime(3000);
  expect(pressed.mock.calls).toEqual([['up'], ['left']]);
});

test('a Wi-Fi name with letters of any language is in the code as phones read it', () => {
  const code = qrcode(0, 'M');
  code.addData(String.fromCharCode(...new TextEncoder().encode('WIFI:S:Café घर;;')));       // one character for each byte of UTF-8
  code.make();
  const dark: string[] = [];
  for (let y = 0; y < code.getModuleCount(); y += 1) for (let x = 0; x < code.getModuleCount(); x += 1) if (code.isDark(y, x)) dark.push(`${x} ${y}`);
  render(<QrCode text="WIFI:S:Café घर;;" />);
  const drawn = screen.getByRole('img').lastElementChild!.getAttribute('d')!.matchAll(/M(\d+ \d+)/g);
  expect([...drawn].map((found) => found[1])).toEqual(dark);
});
