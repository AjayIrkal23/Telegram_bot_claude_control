// The whole area with the real stage: the run of `node qa/press.mjs <area>`.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { AREAS, WEB, actions, inArea, list, outDir, scan } from '../list.mjs';
import { pressAll } from '../press.mjs';
import { runScenes, statesShown, stepsOf } from '../states.mjs';
import { build, openScene } from '../world.mjs';
import { exemptFaults, missingOf } from './judge.mjs';
import { due, overdue, part, stampOf } from './parts.mjs';

export async function pressArea(area, say = console.log) {
  const { stage, endStages } = await import('../../scripts/stage.mjs');
  const { contrast: measure } = await import('../../scripts/contrast.mjs');
  const json = (file) => (existsSync(join(WEB, file)) ? JSON.parse(readFileSync(join(WEB, file), 'utf8')) : {});
  const registry = await actions();
  const items = list(area, { actions: registry });
  const logged = new Set(registry.filter((entry) => entry.log).map((entry) => entry.id));
  const out = outDir(area);
  const saved = part(join(out, 'press.part.json'), stampOf(area));
  if (saved.kept) say(`goes on with the run that was begun: ${saved.kept.units.length} scenes and steps are done (node qa/run.mjs ${area} --fresh starts anew)`);
  else rmSync(join(out, 'shots'), { recursive: true, force: true });
  writeFileSync(join(out, 'list.json'), JSON.stringify(items, null, 1));
  const exempt = json(`qa/exempt/${area}.json`);
  const checked = exemptFaults(items, exempt);
  say(`exempt ${checked.count} of ${items.length} places${checked.faults.length ? `: ${checked.faults.join('; ')}` : ''}`);
  const dist = process.env.QA_DIST ?? await build(mkdtempSync(join(tmpdir(), 'vpc-qa-')));
  const began = Date.now();
  let result;
  try {
    const wanted = process.env.QA_SCENES?.split(',');          // a repair looks at its scenes alone
    result = await pressAll({
      scenes: (await runScenes(area)).filter((scene) => !wanted || wanted.includes(scene.name)),
      open: (scene, options) => openScene(stage, dist, { ...scene, wait: Math.min(scene.wait ?? 300, 200) }, options),
      sites: scan().sites, own: (file) => inArea(file, AREAS[area]) || (area === 'core' && file.startsWith('public/')), root: WEB, shot: join(out, 'shots'),
      expect: json(`qa/expect/${area}.json`), steps: await stepsOf(area), measure, changes: (id) => logged.has(id), log: say,
      kept: saved.kept, keep: saved.keep, due, overdue,
    });
  } finally {
    await endStages();
    if (!process.env.QA_DIST) rmSync(dist, { recursive: true, force: true });
  }
  const { presses, contrast, done, left } = result;
  if (left) {
    say(`NOT FINISHED: ${left} scenes and steps of ${area} are still to be pressed. Run the same command again: it goes on there.`);
    return { presses, contrast, missing: [], left, ok: false };
  }
  saved.end();
  const missing = missingOf(items.filter((item) => !exempt[item.place]), { ...done, states: await statesShown(area) });
  const bad = presses.filter((press) => press.faults.length);
  writeFileSync(join(out, 'presses.json'), JSON.stringify(presses, null, 1));
  writeFileSync(join(out, 'missing.json'), JSON.stringify(missing, null, 1));
  writeFileSync(join(out, 'contrast.json'), JSON.stringify(contrast, null, 1));
  bad.forEach((press) => say(`FAULT ${press.place} (${press.scene}, ${press.size}, ${press.how}, "${press.label}"): ${press.faults.join('; ')}`));
  contrast.forEach((one) => say(`CONTRAST ${one.scene} ${one.size} ${one.theme}: ${one.fault}`));
  missing.forEach((place) => say(`MISSING ${place}`));
  say(`${area}: ${presses.length} presses, ${presses.filter((press) => press.dead).length} dead, ${bad.length} with a fault, ${contrast.length} contrast findings, `
    + `${missing.length} of ${items.length} places not reached, ${Math.round((Date.now() - began) / 1000)} s`);
  return { presses, contrast, missing, left, ok: !bad.length && !contrast.length && !missing.length && !checked.faults.length };
}
