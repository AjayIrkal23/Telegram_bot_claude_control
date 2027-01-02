// The visual check of one area (visual-check.md):
//   node qa/run.mjs <area>              presses every control, then pictures, sheets and packs
//   node qa/run.mjs <area> --list       | --press | --sheets | --frames | --verdicts
//   node qa/run.mjs <area> --fresh      forgets a run that was begun (with any of the above)
//   node qa/run.mjs --changed [<area>…] presses and draws again; only pictures without a verdict are handed out
//   node qa/run.mjs --join              qa/out/verdicts.json and index.html of all areas
// It ends with 0 only when every line of the list has a verdict and no `blocks` or `wrong` fault is open, and with 75 when the
// time of one command was not enough: the same command then goes on (runtime/parts.mjs).
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { AREAS, WEB, actions, list, outDir, scan } from './list.mjs';
import { areaLines, joinAll, scriptFaults } from './index.mjs';
import { NOT_FINISHED, due, part, stampOf } from './runtime/parts.mjs';
import { statesOf } from './states.mjs';

const OUTSIDE = ['chat', 'setup', 'machines', 'frames'];
const json = (file, otherwise) =>(existsSync(file) ? JSON.parse(readFileSync(file, 'utf8')) : otherwise);
const exemptOf = (area) => json(join(WEB, `qa/exempt/${area}.json`), {});
const partOf = (area, phase) => join(outDir(area), `${phase}.part.json`);

/** What is left open of an area: lines without a verdict or a picture, faults of the lookers, faults of the scripts. */
export async function openOf(area) {
  const out = join(WEB, 'qa/out', area);
  const { impossible } = AREAS[area] ? await statesOf(area) : { impossible: {} };
  const lines = areaLines(out, { exempt: exemptOf(area), impossible });
  return {
    lines: lines.length, open: lines.filter((line) => line.open).length, faults: scriptFaults(out).length,
    unpictured: lines.filter((line) => !line.pictured && !line.verdict).map((line) => line.place),
  };
}

/** The build, the browser of the pictures and the stage, for as long as `work` needs them. */
async function withStage(work) {
  const { build, openScene } = await import('./world.mjs');
  const { stage, endStages } = await import('../scripts/stage.mjs');
  const { composer } = await import('./sheets.mjs');
  const dist = process.env.QA_DIST ?? await build(mkdtempSync(join(tmpdir(), 'vpc-qa-')));
  const tool = await composer();
  try {
    return await work({ tool, open: (scene, options) => openScene(stage, dist, scene, options) });
  } finally {
    await tool.close();
    await endStages();
    if (!process.env.QA_DIST) rmSync(dist, { recursive: true, force: true });
  }
}

async function sheets(area) {
  const { runScenes } = await import('./states.mjs');
  const { controlCells, shootStates, swapped } = await import('./runtime/shoot.mjs');
  const { handOut } = await import('./batches.mjs');
  const out = outDir(area);
  if (!existsSync(join(out, 'list.json'))) writeFileSync(join(out, 'list.json'), JSON.stringify(list(area, { actions: await actions() }), null, 1));
  const saved = part(partOf(area, 'sheets'), stampOf(area));
  if (!saved.kept) rmSync(join(out, 'pictures'), { recursive: true, force: true });
  const { states } = await statesOf(area);
  return withStage(async ({ tool, open }) => {
    const { components, sites } = scan();
    const shot = await shootStates({
      scenes: await runScenes(area), open, dir: join(out, 'pictures'), states, components, sites, root: WEB, wanted: 4, names: ['mercy', 'girni'],
      kept: saved.kept, keep: saved.keep, due,
    });
    if (shot.left) {
      console.log(`NOT FINISHED: ${shot.left} scenes of ${area} are still to be drawn. Run the same command again: it goes on there.`);
      return NOT_FINISHED;
    }
    const controls = controlCells(json(join(out, 'presses.json'), []), join(out, 'shots'), json(join(out, 'list.json'), []));
    const cells = await tool.measure([...shot.cells, ...controls]);
    const planted = await tool.measure([...shot.planted, ...swapped(controls)]);
    // A looker reads controls six to a sheet and pages as many as fit.
    const packs = await handOut(tool, cells, planted, out, { most: 6 });
    saved.end();
    console.log(`${area}: ${cells.length} pictures, ${packs.reduce((sum, pack) => sum + pack.sheets.length, 0)} sheets in ${packs.length} packs below ${join(out, 'packs')}`);
    return 0;
  });
}

/** Presses and draws one area; a part of it that was done before is not done again. */
async function pressAndDraw(area) {
  // Pictures that were begun say that the presses of this run are done.
  if (!part(partOf(area, 'sheets'), stampOf(area)).kept) {
    const { pressArea } = await import('./press.mjs');
    if ((await pressArea(area)).left) return NOT_FINISHED;
  }
  return sheets(area);
}

async function frames(area) {
  const { runScenes } = await import('./states.mjs');
  const { shootFrames } = await import('./runtime/shoot.mjs');
  const { contrast: measure } = await import('../scripts/contrast.mjs');
  const dir = outDir('pictures');
  const { states } = await statesOf(area);
  return withStage(async ({ tool, open }) => {
    // A folder for each area: areas that run side by side must not write over each other's pictures.
    const { entries, faults } = await shootFrames({ scenes: await runScenes(area), open, dir: join(dir, area), states, tool, measure });
    writeFileSync(join(dir, `frames-${area}.json`), JSON.stringify(entries.map((one) => ({ ...one, file: `${area}/${one.file}` })), null, 1));
    faults.forEach((fault) => console.log(`FRAME ${fault}`));
    console.log(`${area}: ${entries.filter((one) => !one.planted).length} strips of the five frames, ${faults.length} faults -> qa/out/pictures/frames-${area}.json`);
    return faults.length ? 1 : 0;
  });
}

async function verdicts(area) {
  const { readVerdicts } = await import('./verdicts.mjs');
  for (const pack of readVerdicts(join(WEB, 'qa/out', area)).packs) console.log(`pack ${pack.pack}: ${pack.counts ? 'counts' : `does not count: ${pack.why.slice(0, 5).join('; ')}`}`);
}

async function report(area) {
  const found = await openOf(area);
  found.unpictured.forEach((place) => console.log(`NO PICTURE ${place}`));
  console.log(`${area}: ${found.open} of ${found.lines} lines open, ${found.unpictured.length} without a picture, ${found.faults} faults of the scripts`);
  return found.open || found.faults ? 1 : 0;
}

async function joinReports() {
  const impossible = Object.fromEntries(await Promise.all(Object.keys(AREAS).map(async (name) => [name, (await statesOf(name)).impossible])));
  const names = Object.keys(joinAll(WEB, (name) => ({ exempt: exemptOf(name), impossible: impossible[name] })));
  const results = [];
  for (const name of names) results.push(await report(name));
  console.log(`-> ${join(WEB, 'qa/out/index.html')}`);
  return Math.max(0, ...results);
}

async function changed(named) {
  const all = named.length ? named : (existsSync(join(WEB, 'qa/out')) ? readdirSync(join(WEB, 'qa/out')).filter((name) => AREAS[name]) : []);
  if (!all.length) return 0;
  // Which areas of this round are done: without it a round of many areas would begin with the first one every time.
  const round = part(join(outDir(all[0]), `changed-${all.join('-')}.part.json`), all.join());
  const done = new Set(round.kept);
  for (const area of all.filter((one) => !done.has(one))) {
    if (await pressAndDraw(area) === NOT_FINISHED) return NOT_FINISHED;
    done.add(area);
    round.keep([...done]);
  }
  round.end();
  let worst = 0;
  for (const area of all) worst = Math.max(worst, await report(area));
  return worst;
}

export async function main(args) {
  if (args.includes('--join')) return joinReports();
  if (args.includes('--changed')) return changed(args.filter((arg) => !arg.startsWith('--')));
  const [area, ...flags] = args;
  // chat, setup, machines and frames are no areas of the app: their packs come from lists of others (sheets.mjs --from).
  if (OUTSIDE.includes(area) && flags.includes('--verdicts')) {
    const { outsideEnd } = await import('./verdicts.mjs');
    const { code, lines } = outsideEnd(join(WEB, 'qa/out', area));
    lines.forEach((line) => console.log(`${area}: ${line}`));
    return code;
  }
  if (!AREAS[area]) throw new Error(`node qa/run.mjs <${Object.keys(AREAS).join('|')}> [--list|--press|--sheets|--frames|--verdicts] [--fresh], or <${OUTSIDE.join('|')}> --verdicts`);
  if (flags.includes('--fresh')) for (const phase of ['press', 'sheets']) rmSync(partOf(area, phase), { force: true });
  const only = flags.find((flag) => flag !== '--fresh');
  if (only === '--list') {
    writeFileSync(join(outDir(area), 'list.json'), JSON.stringify(list(area, { actions: await actions() }), null, 1));
    return 0;
  }
  if (only === '--frames') return frames(area);
  if (only === '--verdicts') { await verdicts(area); return report(area); }
  if (only === '--press') {
    const { pressArea } = await import('./press.mjs');
    const found = await pressArea(area);
    return found.left ? NOT_FINISHED : found.ok ? 0 : 1;
  }
  const drawn = await (only === '--sheets' ? sheets(area) : pressAndDraw(area));
  return drawn === NOT_FINISHED ? drawn : report(area);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) process.exitCode = await main(process.argv.slice(2));
