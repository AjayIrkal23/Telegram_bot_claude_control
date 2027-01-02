// A run of one area can take longer than the 900 s that one command gets: what is done is kept after each scene in
// qa/out/<area>/<phase>.part.json, and the same command goes on there. Exit 75 says "not finished, run it again".
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { AREAS, WEB, inArea, sources } from '../list.mjs';
import { sceneFiles } from '../states.mjs';

export const NOT_FINISHED = 75;
const end = Date.now() + Number(process.env.QA_SECONDS ?? 540) * 1000;
export const due = () => Date.now() > end;
/** A scene that is longer than a command is cut all the same, while the command still lives: it gets 900 s. */
export const overdue = () => Date.now() > end + 180_000;

/** The files of the area and what its owner wrote for the check: a change to one of them starts the run anew. */
export function stampOf(area, root = WEB) {
  const written = [`qa/steps/${area}.mjs`, `qa/states/${area}.mjs`, `qa/expect/${area}.json`, `qa/exempt/${area}.json`];
  const own = new Set([...sources(root).filter((file) => inArea(file, AREAS[area])), ...sceneFiles(area), ...written]);
  const hash = createHash('sha256').update(process.env.QA_SCENES ?? '');
  for (const file of own) if (existsSync(join(root, file))) hash.update(file).update(readFileSync(join(root, file)));
  return hash.digest('hex');
}

/** `kept`: what an earlier command of the same run saved, else undefined. `keep(data)` saves (a Set as a list), `end()` forgets. */
export function part(file, stamp) {
  const saved = existsSync(file) ? JSON.parse(readFileSync(file, 'utf8')) : {};
  return {
    kept: saved.stamp === stamp ? saved.data : undefined,
    keep: (data) => writeFileSync(file, JSON.stringify({ stamp, data }, (_, value) => (value instanceof Set ? [...value] : value))),
    end: () => rmSync(file, { force: true }),
  };
}

/** What the presses of a run remember; `kept` is the same, read back from its part. */
export function memoryOf(kept = {}) {
  const sets = (from, ...names) => Object.fromEntries(names.map((name) => [name, new Set(from?.[name])]));
  return {
    presses: kept.presses ?? [], contrast: kept.contrast ?? [], number: kept.number ?? 0, answered: kept.answered ?? false,
    replay: kept.replay ?? {},
    ...sets(kept, 'tried', 'keyboard', 'units'),
    done: { ...sets(kept.done, 'ran', 'ever', 'seen', 'pages', 'answers'), sent: kept.done?.sent ?? [] },
  };
}

/** What a unit returns that the time cut in its middle: it is left to do. */
export const CUT = Symbol('cut');

/**
 * Runs the named pieces of work `[[name, work]]` that are not in `done`. After the time no further one is begun, but one is
 * always done, so that the run gets on. Returns how many are left.
 */
export async function inParts(units, done, keep, late) {
  const left = () => units.filter(([one]) => !done.has(one)).length;
  let worked = 0;
  for (const [name, work] of units) {
    if (done.has(name)) continue;
    if (worked && late()) return left();
    if (await work() === CUT) return left();
    worked += 1;
    done.add(name);
    keep();
  }
  return 0;
}

/**
 * Cuts one unit that is longer than a command behind one of its presses. A command after it walks the unit from its start and
 * takes what was pressed from `memory.replay`: the same walk, without the presses. At least one new press is made a command.
 */
export function pieced(memory, keep) {
  let times = new Map();
  let late = null;            // says when to cut the unit in hand
  let before = null;
  return {
    /** `name`: what is pressed and how; the same name a second time is another press. */
    async press(name, work) {
      times.set(name, (times.get(name) ?? 0) + 1);
      const key = `${name} ${times.get(name)}`;
      if (Object.hasOwn(memory.replay, key)) return memory.replay[key];
      const result = await work();
      memory.replay[key] = result;
      if (late?.()) throw CUT;
      return result;
    },
    /** `cut`: says when this unit gives way to the next command; without it, it is never cut. */
    async unit(cut, work, failed) {
      times = new Map();
      late = cut;
      // What the walk itself marks as tried goes back to what it was before the unit: the next command walks the same way again.
      before = { tried: new Set(memory.tried), keyboard: new Set(memory.keyboard), answered: memory.answered };
      try { await work(); } catch (error) {
        if (error === CUT) { keep({ ...memory, ...before }); return CUT; }
        if (!failed) throw error;
        failed(error);
      }
      memory.replay = {};
      return null;
    },
  };
}
