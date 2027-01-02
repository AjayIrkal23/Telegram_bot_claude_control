import { expect, test } from 'vitest';
import type { Item } from '../types/files.ts';
import { noteOf } from './words.ts';

test('a row that the PC gave no time shows no date of 1970', () => {
  expect(noteOf({ name: 'x', type: 'file', size: 10, mtime: 0 } as Item)).toBe('10 B');
});
