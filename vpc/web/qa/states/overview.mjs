// Overview and its four pages of one figure, in every state that can be. A scene of src/areas/overview/scenes.mjs stands where one
// shows the state already; the others are opened here. The names of the PCs are those of the stage.
import { readRegistry } from '../../src/core/testing/registry.mjs';

const registry = readRegistry();
/** The pages that a PC without GNOME names, as the agent counts them (`handshake.py`). */
const BARE = registry.pages.filter((page) => !registry.desktop.includes(page));
const PAGES =['overview', 'cpu', 'memory', 'gpu', 'disks'];
const NONE = { live: undefined, slow: undefined, identity: undefined, updates: undefined, procs: undefined };

/** A press on a quick switch may lead to the page of another area, which asks for more than a scene of Overview gives. */
export const answers = {
  'claude.account': { claude: 'ajay@docketrun.example (Max)', github: 'ajay' },
  'claude.projects': { root: '/home/ajay', names: [] },
};

export const impossible = {
  'overview/cpu:empty': 'a processor always has figures: without them the page is loading',
  'overview/memory:empty': 'memory always has figures: without them the page is loading',
  'overview/disks:empty': 'a PC without a disk does not start',
};

const offline = async (page, { pcs }) => {
  await page.waitForTimeout(400);
  for (const fake of Object.values(pcs)) { fake.online = false; fake.drop(); }
};
/** A topic that was read and fails afterwards. */
const fails = (topic) => async (page, { pcs }) => {
  await page.waitForTimeout(600);
  const sub = pcs.mercy.heard.findLast((message) => message.t === 'sub' && message.topic === topic);
  pcs.mercy.send({ t: 'res', id: sub.id, ok: false, code: 'failed', msg: 'Something went wrong on mercy. The log of vpc-agent says what.' });
};

export function states(from) {
  const found = {};
  for (const name of PAGES) {
    const page = name === 'overview' ? 'overview' : `overview/${name}`;
    const full = from(name);
    const rest = name === 'overview' ? [] : [name];
    const open = (pc, options, then = async () => {}, wait = 600) => Object.assign((...args) => then(...args), {
      set: { door: 'tg', path: [pc, 'overview', ...rest], pcs: { [pc]: { ...full.set.pcs[pc], ...options } } }, wait,
    });
    Object.assign(found, {
      [`${page}:filled`]: full,
      [`${page}:loading`]: name === 'overview' ? from('overview-loading') : name === 'cpu' ? from('cpu-loading') : open('mercy', { topics: NONE }),
      [`${page}:error`]: name === 'overview' ? from('overview-stale') : name === 'cpu' ? from('cpu-error') : open('mercy', {}, fails(name === 'disks' ? 'slow' : 'live')),
      [`${page}:offline`]: name === 'overview' ? from('overview-offline') : open('mercy', {}, offline),
      [`${page}:locked`]: name === 'overview' ? from('overview-locked') : open('mercy', { unlocked: false }),
      [`${page}:shared`]: name === 'overview' ? from('overview-girni') : open('girni', {}),
      [`${page}:no-desktop`]: open('mercy', { caps: { desktop: false, gnome: false }, pages: BARE }),
    });
  }
  found['overview:empty'] = from('overview-quiet');
  found['overview/gpu:empty'] = from('gpu-none');
  return found;
}
