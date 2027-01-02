import { render } from '@testing-library/react';
import { expect, it } from 'vitest';
import type { Item } from '../types/files.ts';
import { EntryRow } from './EntryRow.tsx';

const nothing = () => {};

it('says no time of an entry whose time cannot be read, rather than the first of January 1970', () => {
  const item: Item = { name: 'stick', type: 'dir', size: 0, mtime: 0, ref: { path: '/media/mercy/stick' } };
  const view = render(<EntryRow item={item} index={0} wide chosen={false} choosing={false} need={nothing} onOpen={nothing} onMenu={nothing} />);
  const row = view.container.textContent;
  expect(row).not.toContain('1970');
  expect(view.container.querySelector('[title*="1970"]')).toBeNull();
});
