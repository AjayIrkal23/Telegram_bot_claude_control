// Packs of 30 sheets of one area (visual-check.md 4): two sheets of each pack hold a planted fault. A pack has the pictures and, for
// each sheet, the numbers and captions of its cells; the words of the page stay in sheets/, so that nobody copies them from there.
import { copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { layout, shape } from './sheets.mjs';
import { readVerdicts } from './verdicts.mjs';

export const PACK = 30;

export const verdictsAt = (out) => (existsSync(join(out, 'verdicts.json')) ? JSON.parse(readFileSync(join(out, 'verdicts.json'), 'utf8')) : {});

/** Which pictures nobody has judged: a verdict belongs to the pixels, so it stays while they stay. */
export const unjudged = (cells, verdicts) => cells.filter((cell) => !verdicts[cell.sha]);

/**
 * Two planted copies into the cells of one pack, each in a half of its own, so that they stand on two sheets among real
 * ones. Where in its half follows from the picture: a place that is the same in every pack would be learned.
 */
export function mix(cells, planted) {
  const out = [...cells];
  const share = Math.floor(cells.length / Math.max(1, planted.length));
  planted.forEach((one, i) => out.splice(i * (share + 1) + (Number.parseInt(String(one.sha).slice(0, 8), 16) % share || 0), 0, one));
  return out;
}

/**
 * The two planted copies of each pack, and the cells beside them. A copy has the caption of the picture that it was made from:
 * the two in one pack would show the looker where to look. So that picture goes to a pack that takes other copies; a single
 * pack is halved for it.
 */
export function apart(groups, planted) {
  const takes = (i) => [...new Set([0, 1].map((n) => planted[(2 * i + n) % planted.length]))].filter(Boolean);
  const twin = (i, cell) => takes(i).some((one) => one.caption === cell.caption);
  const half = Math.ceil((groups[0]?.length ?? 0) / 2);
  const start = groups.length === 1 && planted.length > 2 && groups[0].some((cell) => twin(0, cell)) ? [groups[0].slice(0, half), groups[0].slice(half)] : groups;
  const kept = start.map((group, i) => group.filter((cell) => !twin(i, cell)));
  start.forEach((group, from) => group.filter((cell) => twin(from, cell)).forEach((cell) => {
    const to = kept.findIndex((_, i) => !twin(i, cell));
    kept[to < 0 ? from : to].push(cell);              // every pack takes the same two copies: then there is nowhere else
  }));
  return kept.map((cells, i) => ({ cells, two: takes(i) })).filter((pack) => pack.cells.length);
}

/** The cells of each pack: as many sheets as fit beside the planted ones. */
function groups(cells, most) {
  const sheets = layout(cells.map((cell) => shape({ box: cell.box, count: cell.pictures.length })), most);
  return Array.from({ length: Math.ceil(sheets.length / (PACK - 2)) }, (_, i) => sheets.slice(i * (PACK - 2), (i + 1) * (PACK - 2)).flatMap((sheet) => sheet.cells.map(({ index }) => cells[index])));
}

/** Sheets and packs of the cells that have no verdict yet. `planted`: measured faulted copies; a pack takes two of them. */
export async function handOut(tool, cells, planted, out, { most = 12 } = {}) {
  // The packs go, and the answers of the lookers lie in them: what counts is read first, and nothing is dropped here.
  if (existsSync(join(out, 'cells.json'))) {
    const before = verdictsAt(out);
    readVerdicts(out);
    writeFileSync(join(out, 'verdicts.json'), JSON.stringify({ ...before, ...verdictsAt(out) }, null, 1));
  }
  writeFileSync(join(out, 'cells.json'), JSON.stringify(cells.map(({ sha, place, scene, covers, caption }) => ({ sha, place, scene, covers, caption })), null, 1));
  for (const folder of ['sheets', 'packs']) rmSync(join(out, folder), { recursive: true, force: true });
  // The same picture is judged once: cells.json keeps them all, the looker sees one of them.
  const open = [...new Map(unjudged(cells, verdictsAt(out)).map((cell) => [cell.sha, cell])).values()];
  const packs = [];
  let first = 1;
  for (const [i, { cells: group, two }] of (open.length ? apart(groups(open, most), planted) : []).entries()) {
    const sheets = await tool.write(mix(group, two), join(out, 'sheets'), { first, most });
    first += sheets.length;
    const name = String(i + 1);
    const folder = join(out, 'packs', name);
    mkdirSync(folder, { recursive: true });
    for (const sheet of sheets) {
      copyFileSync(sheet.file, join(folder, `${sheet.number}.png`));
      writeFileSync(join(folder, `${sheet.number}.json`), JSON.stringify({ cells: sheet.cells.map(({ cell, scene, caption }) => ({ cell, scene, caption })) }, null, 1));
    }
    packs.push({ name, folder, sheets: sheets.map((sheet) => sheet.number), planted: two.length });
  }
  writeFileSync(join(out, 'packs.json'), JSON.stringify(packs, null, 1));
  return packs;
}
