// The pages of the desktop in every state that can be. A scene of src/areas/desktop/scenes.mjs stands where one shows the state
// already; the others are opened here from the fake PCs of the scene of the filled page.
import { readRegistry } from '../../src/core/testing/registry.mjs';

const registry = readRegistry();
/** The pages that a PC without GNOME names, as the agent counts them (`handshake.py`). */
const BARE = registry.pages.filter((page) => !registry.desktop.includes(page));
const PAGES =['displays', 'mouse', 'keyboard', 'datetime', 'region', 'about', 'appearance', 'dock', 'multitasking', 'notifications',
  'search', 'apps', 'windows', 'clipboard', 'accessibility', 'privacy', 'sharing', 'color', 'accounts', 'guard'];
/** Pages that read a topic of their own; the others read the rows of a panel with `settings.list`. */
const TOPIC = { displays: 'displays', apps: 'apps', windows: 'windows', guard: 'guard' };
const ROWS = ['mouse', 'keyboard', 'datetime', 'region', 'about', 'appearance', 'dock', 'multitasking', 'search', 'accessibility',
  'privacy', 'sharing', 'color', 'accounts'];

export const impossible = {
  ...Object.fromEntries(ROWS.map((page) => [`${page}:empty`, 'a PC sends every row of the panel, one that it cannot act on with its reason'])),
  'clipboard:loading': 'the page reads nothing until Get from PC is pressed',
  'guard:empty': 'Face Guard always has a state',
};

export function states(from) {
  const nothing = async () => {};
  const found = {};
  for (const page of PAGES) {
    const base = from(page).set;
    const mercy = base.pcs.mercy;
    const open = (pc, over = {}, then = nothing, wait = 600) => Object.assign((...args) => then(...args), {
      set: { door: 'tg', path: [pc, 'settings', page], pcs: { ...base.pcs, [pc]: { ...base.pcs[pc], ...over } } }, wait,
    });
    const acting = (act, run) => ({ acts: { ...mercy.acts, [act]: run } });
    const without = (topic) => ({ topics: { ...mercy.topics, [topic]: undefined } });
    const never = () => new Promise(() => {});
    const fails = () => { throw { code: 'failed', msg: 'The settings of mercy did not answer.', extra: {} }; };
    const offline = async (shown, { pcs }) => {
      await shown.waitForTimeout(600);
      pcs.mercy.online = false;
      pcs.mercy.drop();
    };
    /** A topic that was read and fails afterwards. */
    const broken = async (shown, { pcs }) => {
      await shown.waitForTimeout(400);
      Object.defineProperty(pcs.mercy.options.topics, TOPIC[page], { configurable: true, get() { throw { code: 'failed', msg: 'The settings of mercy did not answer.', extra: {} }; } });
      pcs.mercy.drop();
      await shown.waitForTimeout(900);
    };
    Object.assign(found, {
      [`${page}:filled`]: from(page),
      [`${page}:loading`]: open('mercy', TOPIC[page] ? without(TOPIC[page]) : acting('settings.list', never)),
      [`${page}:error`]: TOPIC[page] ? open('mercy', {}, broken, 900) : open('mercy', acting('settings.list', fails)),
      [`${page}:offline`]: page === 'appearance' ? from('appearance-offline') : open('mercy', {}, offline),
      [`${page}:locked`]: open('mercy', { unlocked: false }),
      [`${page}:shared`]: open('girni'),
      // A PC without GNOME names only the pages that it serves (contracts 29, line 5.1); an address of another says why.
      [`${page}:no-desktop`]: open('mercy', { caps: { ...mercy.caps, desktop: false, gnome: false }, pages: BARE }),
    });
  }
  const got = async (shown) => { await shown.getByRole('button', { name: 'Get from PC' }).click(); await shown.waitForTimeout(350); };
  const reading = (answer) => {
    const base = from('clipboard').set;
    return Object.assign(got, {
      set: { door: 'tg', path: ['mercy', 'settings', 'clipboard'], pcs: { ...base.pcs, mercy: { ...base.pcs.mercy, acts: { ...base.pcs.mercy.acts, 'clip.get': answer } } } }, wait: 600,
    });
  };
  /** A PC where no app has sent a notification yet: the switches for all, and no row for one app. */
  const quiet = () => {
    const base = from('notifications').set;
    const list = base.pcs.mercy.acts['settings.list'];
    const acts = { ...base.pcs.mercy.acts, 'settings.list': (args) => list(args).filter((row) => !row.id.startsWith('app.')) };
    return Object.assign(async () => {}, {
      set: { door: 'tg', path: ['mercy', 'settings', 'notifications'], pcs: { ...base.pcs, mercy: { ...base.pcs.mercy, acts } } }, wait: 600,
    });
  };
  Object.assign(found, {
    'displays:empty': from('displays-empty'),
    'apps:empty': from('apps-empty'),
    'windows:empty': from('windows-empty'),
    'notifications:empty': quiet(),
    'clipboard:filled': from('clipboard-got'),
    'clipboard:empty': reading({ text: '' }),
    'clipboard:error': reading(() => { throw { code: 'failed', msg: 'The clipboard cannot be read just now.', extra: {} }; }),
    'guard:shared': from('guard-absent'),
  });
  return found;
}
