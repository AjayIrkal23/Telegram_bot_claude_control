// What a looker hands in counts only when every cell is judged, the planted faults are found and `reads` is true to the page.
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { areaLines, indexPage } from './index.mjs';
import { judgePack, outsideEnd, readVerdicts, readsTrue } from './verdicts.mjs';

const cells = [
  { cell: '1.1', sha: 'a', text: 'girni\nRestart is due\n3 failed services', caption: 'overview phone light' },
  { cell: '1.2', sha: 'b', text: 'mercy\nMemory 101 of 126 GB', caption: 'memory' },
  { cell: '1.3', sha: 'c', text: 'Processes of girni', caption: 'procs', planted: 'faint' },
];
const good = [
  { cell: '1.1', reads: 'Restart is due', verdict: 'ok' },
  { cell: '1.2', reads: 'Memory 101', verdict: 'fault', what: 'cut off', where: 'title', weight: 'wrong' },
  { cell: '1.3', reads: '', verdict: 'fault', what: 'too pale', where: 'list', weight: 'wrong' },
];

test('a pack counts only when nothing is missing, the planted fault is seen and it was read', () => {
  assert.deepEqual(judgePack(cells, good), { counts: true, why: [], misread: 0 });
  assert.match(judgePack(cells, good.slice(1)).why[0], /1\.1 has no verdict/);
  assert.match(judgePack(cells, [good[0], good[1], { cell: '1.3', reads: 'Processes', verdict: 'ok' }]).why[0], /planted fault \(faint\) that was not seen/);
  assert.match(judgePack(cells, [good[0], { ...good[1], weight: 'bad' }, good[2]]).why[0], /not a verdict/);
  const guessed = (line) => ({ ...line, reads: 'Updates of the system' });
  assert.equal(judgePack(cells, [guessed(good[0]), good[1], good[2]]).counts, true, 'one wrong reading is let pass');
  assert.equal(judgePack(cells, [guessed(good[0]), guessed(good[1]), good[2]]).counts, false, 'more than one is not');
  assert.ok(readsTrue('3 failed services', cells[0]) && !readsTrue('', cells[0]) && !readsTrue('5 failed services', cells[0]));
});

test('packs that came as a list of others end with 0 only when they count and no fault is left', () => {
  const out = mkdtempSync(join(tmpdir(), 'vpc-qa-outside-'));
  assert.deepEqual(outsideEnd(out), { code: 1, lines: ['no packs yet'] });
  mkdirSync(join(out, 'sheets'));
  mkdirSync(join(out, 'packs'));
  writeFileSync(join(out, 'cells.json'), JSON.stringify(cells.slice(0, 2).map((cell) => ({ sha: cell.sha, place: `place-${cell.sha}` }))));
  writeFileSync(join(out, 'sheets/1.json'), JSON.stringify({ cells }));
  writeFileSync(join(out, 'packs.json'), JSON.stringify([{ name: '1', sheets: [1] }]));
  writeFileSync(join(out, 'packs/1.jsonl'), good.map((line) => JSON.stringify(line)).join('\n'));
  const open = outsideEnd(out);
  assert.equal(open.code, 1, 'a wrong fault is left');
  assert.ok(open.lines.includes('FAULT place-b (wrong): cut off (title)'));
  writeFileSync(join(out, 'packs/1.jsonl'), [good[0], { cell: '1.2', reads: 'Memory 101', verdict: 'ok' }, good[2]].map((line) => JSON.stringify(line)).join('\n'));
  assert.equal(outsideEnd(out).code, 0);
  writeFileSync(join(out, 'packs.json'), JSON.stringify([{ name: '1', sheets: [1, 2] }]));
  assert.match(outsideEnd(out).lines[0], /its sheets are gone/);
  rmSync(out, { recursive: true, force: true });
});

test('verdicts are kept by the picture: the planted copy is left out, an older one stays, one of a gone picture goes', () => {
  const out = mkdtempSync(join(tmpdir(), 'vpc-qa-verdicts-'));
  mkdirSync(join(out, 'sheets'));
  mkdirSync(join(out, 'packs'));
  writeFileSync(join(out, 'cells.json'), JSON.stringify([...cells.slice(0, 2), { sha: 'kept' }].map((cell) => ({ sha: cell.sha, covers: ['page:overview'] }))));
  writeFileSync(join(out, 'verdicts.json'), JSON.stringify({ kept: { verdict: 'ok', by: 'another' }, gone: { verdict: 'fault' } }));
  writeFileSync(join(out, 'sheets/1.json'), JSON.stringify({ cells }));
  writeFileSync(join(out, 'packs.json'), JSON.stringify([{ name: '1', sheets: [1] }, { name: '2', sheets: [1] }]));
  writeFileSync(join(out, 'packs/1.jsonl'), good.map((line) => JSON.stringify(line)).join('\n'));
  const { packs, verdicts } = readVerdicts(out);
  assert.deepEqual(packs.map((pack) => pack.counts), [true, false]);
  assert.deepEqual(Object.keys(verdicts).sort(), ['a', 'b', 'kept']);
  assert.equal(verdicts.b.weight, 'wrong');
  assert.equal(verdicts.a.by, 'looker of pack 1');
  assert.equal(JSON.parse(readFileSync(join(out, 'verdicts.json'), 'utf8')).kept.by, 'another');

  writeFileSync(join(out, 'list.json'), JSON.stringify([
    { place: 'page:overview', kind: 'page' }, { place: 'state:overview:empty', kind: 'state' }, { place: 'p', kind: 'control' },
  ]));
  const lines = areaLines(out, { impossible: { 'overview:empty': 'a processor always has figures' } });
  assert.deepEqual(lines.map((line) => line.open), [true, false, true], 'a wrong fault and a line that no picture shows stay open');
  assert.match(lines[1].verdict, /cannot be/);
  assert.match(indexPage({ overview: lines }), /1 controls, 1 pages, 1 states, 0 buttons of the bot; 1 without a verdict\./);
  assert.deepEqual(lines.map((line) => line.pictured), [true, false, false]);

  // What can come back is nothing to picture in an area that changes nothing; a press run that did not reach it says so.
  writeFileSync(join(out, 'list.json'), JSON.stringify([{ place: 'answer:busy', kind: 'answer' }]));
  assert.equal(areaLines(out)[0].open, true, 'no press run yet');
  writeFileSync(join(out, 'missing.json'), JSON.stringify([]));
  assert.match(areaLines(out)[0].verdict, /nothing of this area changes a PC/);
  writeFileSync(join(out, 'missing.json'), JSON.stringify(['answer:busy']));
  assert.equal(areaLines(out)[0].open, true);
  rmSync(out, { recursive: true, force: true });
});
