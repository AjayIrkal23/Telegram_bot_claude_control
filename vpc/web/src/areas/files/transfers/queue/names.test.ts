import { beforeEach, expect, it } from 'vitest';
import { VpcError } from '../lib/core.ts';
import { goOfBatch } from '../lib/goes.ts';
import { data, file, line, type Disk } from '../testing/disk.ts';
import { items, pcs, send, settle, states, withQueue } from '../testing/queue.ts';
import * as control from './control.ts';
import { queue } from './store.ts';

let mercy: Disk;
withQueue();
beforeEach(() => { ({ mercy } = pcs); });
const there = (): Record<string, number> => Object.fromEntries([...mercy.files].map(([path, bytes]) => [path, bytes.length]));

it('never sends two files of one name into a folder side by side', async () => {       // an iPhone calls every photo "image.jpg"
  send([file('image.jpg', 100), file('image.jpg', 200)]);
  send([file('image.jpg', 300)]);
  await settle();
  expect(states()).toEqual(['image.jpg done', 'image (2).jpg done', 'image (3).jpg done']);
  expect(there()).toEqual({ '/d/image.jpg': 100, '/d/image (2).jpg': 200, '/d/image (3).jpg': 300 });
  expect(items()[1].was).toBe('image.jpg');
});

it('does not send a file a second time that is on its way already, and says so', async () => {
  let go_on!: () => void;
  line.hold = new Promise((done) => { go_on = done; });
  send([file('film.mp4', 100)]);
  await settle();
  send([file('film.mp4', 100), file('b.txt', 5)]);
  send([file('film.mp4', 100)]);
  send([file('film.mp4', 100)], { dir: { path: '/e' } });                       // another folder is another file
  line.hold = null;
  go_on();
  await settle();
  expect(there()).toEqual({ '/d/film.mp4': 100, '/d/b.txt': 5, '/e/film.mp4': 100 });
  const twice = [{ name: 'film.mp4', why: 'it is on its way already' }];
  expect(queue.get().batches.map(({ state, left }) => [state, left])).toEqual([['open', []], ['open', twice], ['open', twice], ['open', []]]);
  send([file('film.mp4', 100)]);                                               // it is there now: the PC says so, and he is asked
  await settle();
  expect(states().at(-1)).toBe('film.mp4 taken');
});

it('makes folders alone when nothing more would fit, and says it while the PC does not answer', async () => {
  let go_on!: () => void;
  line.hold = new Promise((done) => { go_on = done; });
  mercy.free = 1000;
  send([file('a.bin', 900)]);
  await settle();
  mercy.free = 100;                                                            // of which the file on its way wants more
  mercy.refuse = () => new VpcError('offline', '');
  send({ files: [], folders: [['empty']], left: [] });
  await settle();
  const folders = () => goOfBatch(queue.get().batches[1], items());
  expect(folders()).toMatchObject({ state: 'waits', note: 'Waits for the line' });
  mercy.refuse = () => null;
  await settle(1000);
  expect(folders()).toMatchObject({ state: 'done', note: '' });
  expect(mercy.folders).toContain('/d/empty');
  line.hold = null;
  go_on();
  await settle();
});

it('gives a file that is kept beside the one on the PC a name that no file on its way has', async () => {
  mercy.files.set('/d/a.txt', data(1));
  let go_on!: () => void;
  line.hold = new Promise((done) => { go_on = done; });
  send([file('a.txt', 10), file('a (2).txt', 20)]);
  await settle();
  control.answer(items()[0].id, 'both', false);
  expect(items()[0].name).toBe('a (3).txt');
  line.hold = null;
  go_on();
  await settle();
  expect(states()).toEqual(['a (3).txt done', 'a (2).txt done']);
  expect(there()).toEqual({ '/d/a.txt': 1, '/d/a (2).txt': 20, '/d/a (3).txt': 10 });
});
