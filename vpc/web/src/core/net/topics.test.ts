import { expect, test } from 'vitest';
import { VpcError } from './error.ts';
import { Topics } from './topics.ts';

/** A PC that answers every subscription until it is locked. */
function pc() {
  let id = 0;
  const wire = {
    locked: false,
    sub: () => (wire.locked ? Promise.reject(new VpcError('locked', 'mercy is locked.')) : Promise.resolve()),
    unsub: () => {},
    nextId: () => (id += 1),
    last: () => id,
  };
  return wire;
}
const answered = () => new Promise((done) => setTimeout(done));

test('after a lock nothing of before is kept, whether somebody looks at it or not', async () => {
  const topics = new Topics();
  const wire = pc();
  topics.connected(wire);
  const shown = topics.use('terms');
  const left = topics.use('procs');
  shown.subscribe(() => {});
  topics.event(wire.last(), 'rows');
  const leave = left.subscribe(() => {});
  topics.event(wire.last(), 'programs');
  leave();                                       // the page of `procs` is left; its values stay for the way back

  wire.locked = true;
  topics.restart();
  await answered();

  expect(shown.get()).toMatchObject({ data: null, error: { code: 'locked' } });
  expect(left.get().data).toBeNull();
});

test('a lock empties what he has left also when nothing that is on view is refused', async () => {
  const topics = new Topics();
  const wire = pc();
  topics.connected(wire);
  const left = topics.use('procs');
  const leave = left.subscribe(() => {});
  topics.event(wire.last(), 'programs');
  leave();

  topics.hide(true);
  topics.hide(false);                            // away and back is no lock: what was read stays greyed
  expect(left.get().data).toBe('programs');
  topics.restart();                              // the link does this at a lock; nobody looks at anything that needs it
  await answered();
  expect(left.get().data).toBeNull();
});

test('a reading that says "locked" later empties its values too, any other error keeps them greyed', () => {
  const topics = new Topics();
  const wire = pc();
  topics.connected(wire);
  const shown = topics.use('terms');
  shown.subscribe(() => {});
  topics.event(wire.last(), 'rows');
  topics.failed(wire.last(), new VpcError('failed', 'no'));
  expect(shown.get()).toMatchObject({ data: 'rows', stale: true });
  topics.failed(wire.last(), new VpcError('locked', 'mercy is locked.'));
  expect(shown.get()).toMatchObject({ data: null, error: { code: 'locked' } });
});

test('a handle that was held while sixty other topics came and went still gets its values', () => {
  const topics = new Topics();
  const held = topics.use('live', { n: 0 });
  for (let n = 1; n <= 60; n += 1) topics.use('live', { n });
  let id = 0;
  topics.connected({ sub: () => Promise.resolve(), unsub: () => {}, nextId: () => (id += 1) });
  held.subscribe(() => {});
  topics.event(id, 'hello');
  expect(held.get().data).toBe('hello');
});
