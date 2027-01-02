import { act as settle, fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../../core/index.ts';
import { renderArea } from '../../../core/testing.tsx';
import { diskOf } from '../testing/disk.ts';
import type { Item } from '../types/files.ts';
import { Preview } from './Preview.tsx';

const item = (name: string, size = 100): Item => ({ name, type: 'file', size, mtime: 1_766_000_000, ref: { path: `/home/mercy/${name}` } });
function show(name: string, more: Record<string, unknown>, { root = false, size = 100 } = {}) {
  const disk = diskOf({}, more);
  const onSeen = vi.fn();
  const view = renderArea(<Preview item={item(name, size)} root={root} onSeen={onSeen} />, { act: disk.answer });
  return { ...view, disk, onSeen };
}
const nothing = () => { throw new VpcError('refused', 'There is no picture of this kind of file.', { reason: 'none' }); };
const lines = () => [...document.querySelectorAll('[data-line]')].map((one) => one.textContent?.trimEnd());

describe('a picture', () => {
  it('comes from the PC, and a PDF page by page', async () => {
    const { disk, onSeen } = show('report.pdf', { 'files.preview': ({ page = 1 }: any) => ({ data_url: `data:image/png;base64,${page}`, pages: 3 }) });
    const picture = await screen.findByRole('img', { name: 'report.pdf, page 1' });
    expect(picture.getAttribute('src')).toBe('data:image/png;base64,1');
    expect(onSeen).toHaveBeenCalledWith('picture');
    fireEvent.click(screen.getByRole('button', { name: 'Next page' }));
    await screen.findByRole('img', { name: 'report.pdf, page 2' });
    expect(disk.of('files.preview')).toEqual([{ path: '/home/mercy/report.pdf' }, { path: '/home/mercy/report.pdf', page: 2 }]);
    expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Page before' }).disabled).toBe(false);
  });

  it('is not made as root, and one that cannot be drawn says so', async () => {
    const { disk } = show('photo.png', { 'rfiles.read': { b64: 'AA', size: 1, binary: true } }, { root: true });
    await screen.findByText('There is nothing to see of this kind of file.');
    expect(disk.of('files.preview')).toEqual([]);
    expect(disk.of('rfiles.read')).toHaveLength(1);
  });

  it('that fails for a reason of its own says that reason, when the file is no text either', async () => {
    const { onSeen } = show('scan.pdf', { 'files.read': { b64: 'AA', size: 1, binary: true }, 'files.preview': () => { throw new VpcError('failed', 'The file is damaged or needs a password.'); } });
    expect(await screen.findByText('The file is damaged or needs a password.')).toBeTruthy();
    expect(onSeen).toHaveBeenLastCalledWith('nothing');
  });

  it('is looked for of a document that is no text', async () => {
    const { onSeen } = show('letter.docx', { 'files.read': { b64: 'AA', size: 1, binary: true }, 'files.preview': nothing });
    await screen.findByText('There is nothing to see of this kind of file.');
    expect(onSeen).toHaveBeenLastCalledWith('nothing');
  });
});

describe('a text', () => {
  const PIECE = 262_144;
  // "ä" has two bytes; the first piece ends in the middle of one, so the PC gives one letter less.
  const START = `first line\n${'ä'.repeat(131_066)}`;
  const file = (args: any) => {
    if (args.tail) return { text: 'the last line\n', size: 600_000, binary: false };
    return args.offset === 0 ? { text: START, size: 600_000, binary: false } : { text: `ä\nsecond piece at ${args.offset}`, size: 600_000, binary: false };
  };

  it('goes on right after the last whole letter, and shows its end', async () => {
    const { disk } = show('big.log', { 'files.read': file }, { size: 600_000 });
    await waitFor(() => expect(lines()[0]).toBe('first line'));
    expect(disk.of('files.read')).toEqual([{ path: '/home/mercy/big.log', offset: 0, limit: PIECE, tail: false }]);
    fireEvent.click(screen.getByRole('button', { name: /^Read on, / }));
    await waitFor(() => expect(lines().at(-1)).toBe(`second piece at ${11 + 2 * 131_066}`));
    expect(lines()[1]).toBe('ä'.repeat(131_067));                            // no letter lost and none twice
    fireEvent.click(screen.getByRole('tab', { name: 'End' }));
    await waitFor(() => expect(lines()[0]).toBe('the last line'));
    expect(disk.of('files.read').at(-1)).toMatchObject({ tail: true });
    fireEvent.click(screen.getByRole('tab', { name: 'Start' }));
    await waitFor(() => expect(lines()[0]).toBe('first line'));
  });

  it('never calls its beginning the end: not while that is on its way, not when it does not come, and not when it comes too late', async () => {
    const answers: { ok: (piece: object) => void; no: (why: VpcError) => void }[] = [];
    show('big.log', { 'files.read': (args: any) => (args.tail ? new Promise((ok, no) => { answers.push({ ok, no }); }) : file(args)) }, { size: 600_000 });
    await waitFor(() => expect(lines()[0]).toBe('first line'));
    const tab = (name: string) => settle(async () => { fireEvent.click(screen.getByRole('tab', { name })); });
    await tab('End');
    expect(screen.queryByText(/^The last /)).toBeNull();
    await settle(async () => { answers[0].no(new VpcError('timeout', 'mercy did not answer.')); });
    expect(screen.getByText('mercy did not answer.')).toBeTruthy();
    expect(screen.getByRole('tab', { name: 'Start' }).getAttribute('aria-selected')).toBe('true');
    expect(lines()[0]).toBe('first line');
    await tab('End');
    await tab('Start');
    await settle(async () => { answers[1].ok({ text: 'the last line\n', size: 600_000, binary: false }); });
    expect(lines()[0]).toBe('first line');
    expect(screen.queryByText('mercy did not answer.')).toBeNull();
  });

  it('is looked through, and a file of strangers is only ever text', async () => {
    show('page.html', { 'files.read': { text: '<img src=x onerror=alert(1)>\r\nError one\nfine\nerror two\n', size: 60, binary: false } });
    await waitFor(() => expect(lines()[0]).toBe('<img src=x onerror=alert(1)>'));
    expect(document.querySelector('img')).toBeNull();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'error' } });
    await waitFor(() => expect(screen.getByText('1 of 3')).toBeTruthy());
    fireEvent.click(screen.getByRole('button', { name: 'Next place' }));
    expect(screen.getByText('2 of 3')).toBeTruthy();
    expect(document.querySelector('mark[data-now]')?.textContent).toBe('Error');
  });

  it('says why it cannot be read', async () => {
    const { onSeen } = show('secret.txt', { 'files.read': () => { throw new VpcError('refused', 'No permission.', { reason: 'permission' }); } });
    await screen.findByText('No permission.');
    await settle(async () => {});
    expect(onSeen).toHaveBeenLastCalledWith('nothing');
  });
});
