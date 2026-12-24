// @vitest-environment jsdom
import { createHash } from 'node:crypto';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { FakeDisk, FakeDrafts, PROJECT } from '../testing/disk.ts';
import type { Calls } from '../types/code.ts';
import { Desk } from './desk.ts';
import { compare, heard, look, save } from './versions.ts';

/**
 * He saves while Claude writes the same file, and every answer takes as long as it likes. Each step is let through by hand, in every order that there is: the unlock, what
 * the PC does (saves, reads, looks for the topic) and the moment at which its answer is here. No clock and no load has a part in it.
 */
const AT = `${PROJECT.root}/notes.txt`;
const CLAUDE = 'Claude';
/** Inside a row the order is fixed: an answer comes after what it answers. */
const ROWS = [['unlock', 'save', 'saved'], ['read', 'has read'], ['watch', 'told'], [CLAUDE]];

function* orders(rows: string[][], before: string[] = []): Generator<string[]> {
  if (rows.every((row) => !row.length)) { yield before; return; }
  for (const [i, [next, ...rest]] of rows.entries()) if (next) yield* orders(rows.map((row, at) => (at === i ? rest : row)), [...before, next]);
}
vi.setConfig({ testTimeout: 120_000 });
/** Everything that follows from a step, without a clock: the sums are made at once here. */
const settled = async () => { for (let i = 0; i < 60; i += 1) await null; };
beforeEach(() => {
  vi.spyOn(crypto.subtle, 'digest').mockImplementation(async (_, data) => new Uint8Array(createHash('sha256').update(new Uint8Array(data as ArrayBuffer)).digest()).buffer);
});
afterEach(() => { vi.restoreAllMocks(); });

/** One course of things. `seen`: he has compared and wants his text over the version that stood there. */
async function run(order: string[], seen: boolean, claude: (disk: FakeDisk) => void) {
  const disk = new FakeDisk({ [AT]: 'one\n' });
  const gates = new Map<string, () => void>();
  const gate = (name: string) => new Promise<void>((open) => { gates.set(name, open); });
  let slow = false;
  let reads = 0;
  let saves = 0;
  const calls: Calls = {
    open: async (path) => {
      if (!slow || (reads += 1) > 1) return disk.open(path);                      // only the first is slow; whatever the page asks after that is answered at once
      await gate('read');
      const answer = await disk.open(path).then((found) => () => found, (error) => () => { throw error; });
      await gate('has read');
      return answer();
    },
    save: async (path, text, over) => {
      if ((saves += 1) > 1) return disk.save(path, text, over);
      await gate('unlock');
      await gate('save');
      const answer = await disk.save(path, text, over).then((done) => () => done, (error) => () => { throw error; });
      await gate('saved');
      return answer();
    },
  };
  const desk = new Desk('mercy', new FakeDrafts());
  desk.calls = calls;
  await desk.arrive(AT);
  const file = desk.find(AT)!;
  desk.updated(file, { state: file.state.update({ changes: { from: 0, insert: 'mine\n' }, userEvent: 'input.type' }).state, docChanged: true, selectionSet: true } as never);
  if (seen) { disk.write(AT, 'seen\n'); await look(desk, file); compare(desk, file); }
  slow = true;
  void look(desk, file);                                                          // one is on its way already
  const saving = save(desk, file);
  await settled();
  let rows: Awaited<ReturnType<FakeDisk['rows']>> = [];
  for (const step of order) {
    if (step === CLAUDE) claude(disk);
    else if (step === 'watch') rows = await disk.rows([AT]);
    else if (step === 'told') heard(desk, rows);
    else gates.get(step)!();
    await settled();
  }
  await saving;
  await settled();
  const text = () => file.state.doc.toString();
  return { disk, desk, file, text, tell: async () => { heard(desk, await disk.rows([AT])); await settled(); } };
}

/** What went wrong in how many orders, with the first of them. */
class Wrong {
  found: Record<string, string> = {};
  #count: Record<string, number> = {};
  say(what: string, order: string[]): void {
    this.#count[what] = (this.#count[what] ?? 0) + 1;
    this.found[what] = `${this.#count[what]} times, ${this.found[what]?.replace(/^\d+ times, /, '') ?? order.join(', ')}`;
  }
}

const ALL = [...orders(ROWS)];
test('these are all of them', () => { expect([ALL.length, new Set(ALL.map(String)).size]).toEqual([1680, 1680]); });

test.each([
  ['he writes on', false], ['he has compared', true],
])('Claude writes, %s: in every order his page shows both as soon as the PC has refused, and nobody is written over', async (_, seen) => {
  const wrong = new Wrong();
  for (const order of ALL) {
    const { disk, desk, file, text, tell } = await run(order, seen, (at) => at.write(AT, 'by Claude\n'));
    const refused = order.indexOf(CLAUDE) < order.indexOf('save');
    const both = () => file.trouble?.kind === 'changed' && file.trouble.theirs.doc.toString() === 'by Claude\n' && text() === 'mine\none\n';
    const say = (what: string) => wrong.say(what, order);
    if (disk.text(AT) !== 'by Claude\n') say('Claude is written over');
    if (refused && !both()) say('refused, and he does not see both');
    if (refused && !file.dirty) say('his text counts as saved');
    // The next row, three seconds later. What he had saved before Claude wrote is Claude's now, and he sees that one.
    await tell();
    if (refused ? !both() : text() !== 'by Claude\n' || file.dirty) say('three seconds later');
    // Whatever stands there now, the next Save goes over nothing that he has not had beside his text.
    const beside = file.comparing?.doc.toString();
    await save(desk, file);
    if (disk.text(AT) !== 'by Claude\n' && beside !== 'by Claude\n') say('the next Save goes over Claude');
    desk.forget();
  }
  expect(wrong.found).toEqual({});
});

test('Claude takes the file away: in every order he is told, and his text stays', async () => {
  const wrong = new Wrong();
  for (const order of ALL) {
    const { disk, desk, file, text, tell } = await run(order, false, (at) => { at.files.delete(AT); });
    const refused = order.indexOf(CLAUDE) < order.indexOf('save');
    if (refused && file.trouble?.kind !== 'gone') wrong.say('refused, and he is not told', order);
    await tell();
    if (file.trouble?.kind !== 'gone' || text() !== 'mine\none\n') wrong.say('three seconds later', order);
    if (disk.files.has(AT)) wrong.say('it is there again by itself', order);
    desk.forget();
  }
  expect(wrong.found).toEqual({});
});
