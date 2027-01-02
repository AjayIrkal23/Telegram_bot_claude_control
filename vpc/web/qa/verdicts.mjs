// Reads what the lookers wrote and says for each pack whether it counts (visual-check.md 4): every cell judged, each planted fault
// found, and `reads` true to what the page said. A verdict belongs to the SHA-256 of the pixels, so it stays while they stay.
import { existsSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { verdictsAt } from './batches.mjs';

const WEIGHTS = new Set(['blocks', 'wrong', 'small']);
const words = (text) => String(text ?? '').toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean);

/** Whether what he says he read can be read there: its first words stand on the picture or in its caption. */
export function readsTrue(reads, cell) {
  const there = new Set(words(`${cell.text} ${cell.caption}`));
  const first = words(reads).slice(0, 4);
  return first.length > 0 && first.every((word) => there.has(word));
}

/** `cells`: the cells of the pack as the tool knows them; `lines`: what the looker wrote. */
export function judgePack(cells, lines) {
  const byCell = new Map(lines.map((line) => [String(line.cell), line]));
  const why = [];
  let misread = 0;
  for (const cell of cells) {
    const line = byCell.get(cell.cell);
    if (!line) { why.push(`cell ${cell.cell} has no verdict`); continue; }
    if (!['ok', 'fault'].includes(line.verdict) || (line.verdict === 'fault' && (!line.what || !WEIGHTS.has(line.weight)))) why.push(`cell ${cell.cell}: not a verdict`);
    if (cell.planted) {
      if (line.verdict !== 'fault') why.push(`cell ${cell.cell} holds a planted fault (${cell.planted}) that was not seen`);
    } else if (!readsTrue(line.reads, cell)) misread += 1;
  }
  if (misread > 1) why.push(`"reads" is not true in ${misread} cells`);
  return { counts: !why.length, why, misread };
}

/** The verdicts of a pack that counts, by the picture; a planted copy is nobody's picture. */
export const verdictsOf = (cells, lines, by, at) => Object.fromEntries(cells.filter((cell) => !cell.planted).flatMap((cell) => {
  const line = lines.find((one) => String(one.cell) === cell.cell);
  return line ? [[cell.sha, { verdict: line.verdict, what: line.what ?? '', where: line.where ?? '', weight: line.verdict === 'fault' ? line.weight : '', by: line.by ?? by, at }]] : [];
}));

/** Reads every finished pack of an area and writes its verdicts.json. Verdicts of pictures that are gone are dropped. */
export function readVerdicts(out) {
  const packs = existsSync(join(out, 'packs.json')) ? JSON.parse(readFileSync(join(out, 'packs.json'), 'utf8')) : [];
  const shown = new Set(JSON.parse(readFileSync(join(out, 'cells.json'), 'utf8')).map((cell) => cell.sha));
  const kept = Object.fromEntries(Object.entries(verdictsAt(out)).filter(([sha]) => shown.has(sha)));
  const said = [];
  for (const pack of packs) {
    const file = join(out, 'packs', `${pack.name}.jsonl`);
    const sheets = pack.sheets.map((sheet) => join(out, 'sheets', `${sheet}.json`));
    const gone = sheets.some((one) => !existsSync(one));
    if (!existsSync(file) || gone) { said.push({ pack: pack.name, counts: false, why: [gone ? 'its sheets are gone' : 'no verdicts yet'] }); continue; }
    const cells = sheets.flatMap((sheet) => JSON.parse(readFileSync(sheet, 'utf8')).cells);
    const bad = [];
    const lines = readFileSync(file, 'utf8').split('\n').filter(Boolean).flatMap((line, i) => {
      try { return [JSON.parse(line)]; } catch { bad.push(`line ${i + 1} is not JSON`); return []; }
    });
    const judged = judgePack(cells, lines);
    const why = [...bad, ...judged.why];
    if (!why.length) Object.assign(kept, verdictsOf(cells, lines, `looker of pack ${pack.name}`, statSync(file).mtime.toISOString()));
    said.push({ pack: pack.name, counts: !why.length, why });
  }
  writeFileSync(join(out, 'verdicts.json'), JSON.stringify(kept, null, 1));
  return { packs: said, verdicts: kept };
}

/** For the packs that come as lists of others (chat, setup, machines, frames), which have no lines: whether every pack counts and no fault is left. */
export function outsideEnd(out) {
  if (!existsSync(join(out, 'packs.json'))) return { code: 1, lines: ['no packs yet'] };
  const { packs, verdicts } = readVerdicts(out);
  const places = new Map(JSON.parse(readFileSync(join(out, 'cells.json'), 'utf8')).map((cell) => [cell.sha, cell.place]));
  const faults = Object.entries(verdicts).filter(([, one]) => ['blocks', 'wrong'].includes(one.weight));
  const lines = [
    ...packs.map((pack) => `pack ${pack.pack}: ${pack.counts ? 'counts' : `does not count: ${pack.why.slice(0, 5).join('; ')}`}`),
    ...faults.map(([sha, one]) => `FAULT ${places.get(sha)} (${one.weight}): ${one.what} (${one.where})`),
    `${faults.length} faults to repair`,
  ];
  return { code: packs.every((pack) => pack.counts) && !faults.length ? 0 : 1, lines };
}
