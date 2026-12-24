import { expect, test } from 'vitest';
import { formatAgo, formatBytes, formatClock, formatDuration } from './format.ts';
import { PinBuffer } from './pin.ts';

const typed = (text: string) => { const buffer = new PinBuffer(); [...text].forEach((char) => buffer.push(char)); return buffer; };

test('a PIN is bytes that are gone once they were taken', () => {
  const buffer = typed('12ü4');
  buffer.pop();
  expect(buffer.length).toBe(3);
  expect(new TextDecoder().decode(buffer.take())).toBe('12ü');
  expect(buffer.length).toBe(0);
  expect(buffer.take()).toHaveLength(0);
});

test('a new PIN has 6 to 32 characters, is no repetition and no straight run', () => {
  expect(typed('12345').weakness()).toMatch(/At least 6/);
  expect(typed('777777').weakness()).toMatch(/repeated/);
  expect(typed('123456').weakness()).toMatch(/straight/);
  expect(typed('654321').weakness()).toMatch(/straight/);
  expect(typed('246813').weakness()).toBeNull();
  expect(typed('x'.repeat(40)).length).toBe(32);
});

test('two typings are compared without ever being text', () => {
  expect(typed('246813').sameAs(typed('246813'))).toBe(true);
  expect(typed('246813').sameAs(typed('246814'))).toBe(false);
});

test('figures are short and never lie about their size', () => {
  expect([0, 999, 1023, 14.2 * 1024 ** 3, 2.1 * 1024 ** 2].map(formatBytes)).toEqual(['0 B', '999 B', '1.0 KB', '14 GB', '2.1 MB']);
  expect([8, 60, 27 * 60, 7500, 90_000].map(formatDuration)).toEqual(['8 s', '1 min', '27 min', '2 h 5 min', '1 d 1 h']);
  expect(formatClock(252)).toBe('4:12');
  expect([10, 180, 7200, 86_400 * 9].map((ago) => formatAgo(1000_000 - ago, 1000_000))).toEqual(['just now', '3 min ago', '2 h ago', '9 days ago']);
});