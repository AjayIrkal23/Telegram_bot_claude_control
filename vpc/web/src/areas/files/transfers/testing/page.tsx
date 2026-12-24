import { act as settle, fireEvent, render, screen, within } from '@testing-library/react';
import { Shell } from '../../../../core/shell/Shell.tsx';
import { replace } from '../../../../core/state/nav.ts';
import type { FakeLink } from '../../../../core/testing/fakeLink.ts';
import { forgetPlaces } from '../../hooks/usePlaces.ts';
import area from '../../index.tsx';
import { diskOf, entry, HOME } from '../../testing/disk.ts';
import type { Entry } from '../../types/files.ts';
import { stopCopy } from '../queue/copy.ts';
import { dropBatch, stop } from '../queue/control.ts';
import { clearQueue, queue } from '../queue/store.ts';
import type { Row } from '../types.ts';
import { twoPcs, type Disk } from './disk.ts';
// The app loads these when they are needed. Here they are there before a test begins, so that its time does not go into reading files on a busy PC.
import '../../FilesPage.tsx';
import '../inbox/inbox.ts';
import '../queue/all.ts';

export type Pcs = { mercy: Disk; girni: Disk; links: Record<string, FakeLink> };
type Folders = Record<string, Entry[]>;
const FOLDERS: Folders = { '/home/mercy': HOME, '/home/mercy/Downloads': [entry('old.pdf')], '/home/mercy/photos': [entry('a.jpg', { size: 10 }), entry('b.jpg', { size: 20 }), entry('raw')], '/home/mercy/photos/raw': [entry('c.raw', { size: 30 })] };

/** The whole app with both PCs behind it, each with folders to look at and a disk that takes files. */
export async function openApp(path: string[], more: { folders?: Folders; before?: (pcs: Pcs) => void } = {}): Promise<Pcs & { unmount: () => void }> {
  forgetPlaces();
  const pcs = twoPcs([area]);
  for (const disk of [pcs.mercy, pcs.girni]) {
    const { answer } = diskOf({ ...FOLDERS, ...more.folders });
    for (const id of ['files.places', 'files.list', 'files.stat', 'rfiles.list']) disk.more[id] ??= (args) => answer(id, args);
  }
  more.before?.(pcs);
  replace(path);
  const { unmount } = render(<Shell />);
  await settle(async () => {});
  return { ...pcs, unmount };
}

/** Takes everything off the queue, which outlives every page. */
export async function emptyQueue(): Promise<void> {
  await settle(async () => {
    const { items, copies, batches } = queue.get();
    stop(items.map(({ id }) => id));
    copies.forEach(({ id }) => stopCopy(id));
    batches.forEach(({ id }) => dropBatch(id));
    clearQueue();
    await new Promise((done) => { setTimeout(done, 5); });
  });
}

export const row = (more: Partial<Row>): Row => ({ id: 'r1', dir: 'up', name: 'film.mp4', folder: '/home/mercy/Downloads', size: 1000, done: 1000, state: 'done', via: 'app', device: 'Test', started: 1_766_460_000, ended: 1_766_460_100, ...more });
export const sheet = () => within(screen.getAllByRole('dialog').at(-1)!);
/** Selects these files in the list on view, as soon as they stand there. By their labels: looking through all the roles of a page takes many times as long. */
export const mark = async (...names: string[]) => { for (const name of names) { const box = await screen.findByLabelText(`Select ${name}`, undefined, { timeout: 5000 }); await settle(async () => { fireEvent.click(box); }); } };
