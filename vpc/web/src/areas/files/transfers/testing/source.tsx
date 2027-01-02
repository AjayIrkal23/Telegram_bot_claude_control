import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { vi } from 'vitest';
import type { Row } from '../types.ts';
import { mark, row, sheet, type Pcs } from './page.tsx';

export const press = async (name: string | RegExp, inside: { getByRole: typeof screen.getByRole } = screen) => settle(async () => { fireEvent.click(inside.getByRole('button', { name })); });
export const strip = () => within(screen.getByRole('region', { name: 'Transfers' }));
export const card = async () => within(await screen.findByRole('region', { name: 'mercy to girni' }));

/** The source hears of the copy as `vpc/agent/transfercopy.py` does, and its list says what `answer` gives. */
export function source(pcs: Pcs, answer: (query: URLSearchParams) => Response | Promise<Response> = (query) => Response.json({ id: query.get('copy') })) {
  const told: URL[] = [];
  pcs.mercy.more['files.download'] = () => ({ url: `/dl/D${told.length}`, name: 'x', id: 'd' });
  vi.stubGlobal('fetch', vi.fn(async (address: string) => { const url = new URL(address); told.push(url); return answer(url.searchParams); }));
  const says = async (more: Partial<Row>) => settle(async () => pcs.links.mercy.tell('transfers', { rows: [row({ id: told.at(-1)!.searchParams.get('copy')!, dir: 'down', peer: 'girni', state: 'running', folder: '/home/mercy', ended: undefined, over: '0', files_done: 0, ...more })] }));
  return { told, says };
}

/** Selects them on mercy and says that they should go to Downloads on girni. */
export async function copyOver(...files: string[]): Promise<void> {
  await mark(...files);
  await press('Copy to girni');
  await waitFor(() => { if (sheet().getByText('Copy to Downloads').closest('button')!.disabled) throw new Error('The folder is not open yet.'); });
  await settle(async () => { fireEvent.click(sheet().getByText('Copy to Downloads')); });
}
