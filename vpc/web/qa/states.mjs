// The scenes of an area and its states and steps: what stands in src/…/scenes.mjs is used as it is; qa/states/<area>.mjs adds what
// is missing and says what cannot be, qa/steps/<area>.mjs says how a control is reached that no scene shows.
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { WEB } from './list.mjs';
import { longer } from './longest.mjs';

export const sceneFiles = (area) => (['core', 'login', 'pcs'].includes(area) ? ['scripts/scenes.mjs']
  : [`src/areas/${area === 'transfer' ? 'files' : area}/scenes.mjs`]);

async function load(path, root = WEB) {
  return existsSync(join(root, path)) ? import(pathToFileURL(join(root, path))) : {};
}

/** The scenes of the files of an area; `only` of its states names those that are its own, where areas share a file. */
export async function scenesOf(area) {
  let found = (await Promise.all(sceneFiles(area).map((file) => load(file)))).flatMap((module) => module.scenes ?? []);
  // The scenes of the transfer pages stand among those of files, whose disk they need: each of the two areas takes its own.
  if (area === 'files' || area === 'transfer') {
    const { transferScenes } = await load('src/areas/files/transfers/scenes.mjs');
    const theirs = new Set(transferScenes?.({ scene: (name) => name, refused: () => null, LONG: 'x' }));
    found = found.filter((scene) => theirs.has(scene.name) === (area === 'transfer'));
  }
  const { only } = await load(`qa/states/${area}.mjs`);
  return only ? found.filter((scene) => only.includes(scene.name)) : found;
}

export const stepsOf = async (area) => (await load(`qa/steps/${area}.mjs`)).steps ?? {};

/**
 * `states`: `{ "<page>:<state>": async (page, world) => … }`; a `set` on the function is what the stage is opened with.
 * `impossible`: `{ "<page>:<state>": "why" }`. `from(name)` of a state is a scene of the area.
 */
export async function statesOf(area) {
  const scenes = await scenesOf(area);
  const from = (name) => {
    const scene = scenes.find((one) => one.name === name);
    if (!scene) throw new Error(`qa/states/${area}.mjs: there is no scene "${name}"`);
    return Object.assign(async (page, world) => scene.do?.({ page, pcs: world.pcs }, world), { set: scene.set, wait: scene.wait, scene: name });
  };
  const module = await load(`qa/states/${area}.mjs`);
  // `answers`: what the fake PCs answer to an action that a scene of the area has no answer for (a press may lead further).
  return { states: module.states?.(from) ?? {}, impossible: module.impossible ?? {}, answers: module.answers ?? {} };
}

/**
 * Gives the PCs of a `set` the answers of the states. `pcs` is read anew at each opening: a scene whose PC changes its own state
 * gives a new one there (`get pcs()`), and one reading for all would begin the second press where the first one ended.
 */
export const answeringWith = (answers) => (set = {}) => ({
  ...set,
  get pcs() {
    const read = set.pcs ?? {};
    return Object.fromEntries([...new Set([...Object.keys(read), set.path?.[0]].filter(Boolean))]
      .map((pc) => [pc, { ...read[pc], acts: { ...answers, ...read[pc]?.acts } }]));
  },
});

/** The scenes of a run: those of the area, the states that are not one of them, and each usual page once more with the longest texts. */
export async function runScenes(area) {
  const { states, answers } = await statesOf(area);
  const answering = answeringWith(answers);
  const scenes = (await scenesOf(area)).map((scene) => ({ ...scene, set: answering(scene.set) }));
  const own =Object.entries(states).filter(([, state]) => !state.scene)
    .map(([name, state]) => ({ name: name.replace(':', '-'), set: answering(state.set), wait: state.wait, again: state.again, do: (shown, world) => state(shown.page, world) }));
  const usual = Object.entries(states).filter(([name]) => name.endsWith(':filled'))
    .map(([name, state]) => ({ name: name.replace(':filled', '-longest'), set: longer(answering(state.set)), wait: state.wait, do: (shown, world) => state(shown.page, world), still: true }));
  return [...scenes, ...own, ...usual];
}

/** The state places that a run has shown: a scene that a state names, or a state of its own, or a reason why there is none. */
export async function statesShown(area) {
  const { states, impossible } = await statesOf(area);
  const named = Object.keys(states);
  return new Set([...named, ...Object.keys(impossible), ...named.filter((name) => name.endsWith(':filled')).map((name) => name.replace(':filled', ':longest'))].map((name) => `state:${name}`));
}
