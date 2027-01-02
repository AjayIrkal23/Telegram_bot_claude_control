// The phone layout, measured (ui-shell.md 2.1).   node scripts/fit.mjs [<area>…|all]
// Builds the named areas once, opens every scene of src/areas/<area>/scenes.mjs (without an area those of the core), and the states of
// qa/states that no scene shows, at all sizes of the table in atsizes.mjs and ends with an error that names scene, size and element
// (contrast is read once in each scene). Scenes are those of look.mjs; `set.size` keeps a scene
// on the phone ('phone') or on a computer (any other; one with a width of its own is measured there too). No server; everything ends
// with the command.
//   VPC_ONLY=<part of a name>   only these scenes            VPC_SHOTS=<folder>   a picture of each scene at each size
//   VPC_AT_ONCE=1               one window at a time, where memory is short (0.5 GB)
import { existsSync, mkdirSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { atSizes, scenesToFit, windowsOf } from './atsizes.mjs';
import { inWindows, web, withBuild } from './built.mjs';

const areas = process.argv.slice(2);
const known = existsSync(join(web, 'src/areas')) ? readdirSync(join(web, 'src/areas')).filter((name) => existsSync(join(web, 'src/areas', name, 'index.tsx'))) : [];
const files = [
  ...(!areas.length || areas.includes('all') ? [{ area: 'core', path: join(web, 'scripts/scenes.mjs') }] : []),
  ...(areas.includes('all') ? known : areas).map((area) => ({ area, path: join(web, 'src/areas', area, 'scenes.mjs') })),
];
const missing = files.filter(({ path }) => !existsSync(path));
if (missing.length) {
  console.error(missing.map(({ area }) => `there is no src/areas/${area}/scenes.mjs`).join('\n'));
  process.exit(2);
}

const shots = process.env.VPC_SHOTS;
if (shots) mkdirSync(shots, { recursive: true });
const jobs = [];
for (const { area, path } of files) {
  for (const scene of await scenesToFit(area, path)) {
    if (!scene.name.includes(process.env.VPC_ONLY ?? '')) continue;
    const name = area === 'core' ? scene.name : `${area}/${scene.name}`;
    jobs.push(...windowsOf(scene).map((one, i) => ({ name, scene, ...one, read: i === 0 })));
  }
}
if (!jobs.length) {          // a wrong name in VPC_ONLY must not look like a clean run
  console.error('no scene was looked at');
  process.exit(2);
}
let faults = 0;
let looks = 0;
let unseen = 0;
const OFTEN = 3;             // a fault of the bar at the top stands in every scene and would bury what is wrong in one of them
const places = new Map();

async function look(dist, job) {
  const found = await atSizes(dist, job, shots);
  faults += found.wrong.size;
  looks += found.looks;
  unseen += found.skipped.length;
  const lines = [...found.wrong].flatMap(([what, where]) => {
    const line = `   ${what}   [${where.join(', ')}]`;
    if (!places.has(line)) places.set(line, []);
    return places.get(line).push(job.name) > OFTEN ? [] : [line];
  });
  if (found.skipped.length) lines.push(`   not looked at: its sheet closes there and the steps of the scene do not work at that size   [${found.skipped.join(', ')}]`);
  if (lines.length) console.log(`${job.name}\n${lines.join('\n')}`);
}

await withBuild(areas, (dist) => inWindows(jobs, (job) => look(dist, job)));
for (const [line, names] of places) if (names.length > OFTEN) console.log(`also in ${names.slice(OFTEN).join(', ')}\n${line}`);
const note = unseen ? ` (${unseen} sizes not looked at, see above)` : '';
console.log(faults ? `${faults} findings in ${looks} looks${note}` : `nothing cut off, covered or too small in ${looks} looks${note}`);
process.exitCode = faults ? 1 : 0;
