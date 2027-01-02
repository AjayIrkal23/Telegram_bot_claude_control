// The pages of Devices in every state that can be. A scene of src/areas/devices/scenes.mjs stands where one shows the state
// already; the others are opened here from the fake PCs of the scene of the filled page.
const PAGES = ['bluetooth', 'sound', 'media', 'printers', 'cameras', 'drives'];
const TOPIC = { bluetooth: 'bt', sound: 'sound', media: 'media', printers: 'printers', cameras: 'cameras', drives: 'drives' };

export const impossible = {};

export function states(from) {
  const nothing = async () => {};
  const found = {};
  for (const page of PAGES) {
    const base = from(page).set;
    const mercy = base.pcs.mercy;
    const open = (pc, over = {}, then = nothing, wait = 600) => Object.assign((...args) => then(...args), {
      set: { door: 'tg', path: [pc, 'settings', page], pcs: { ...base.pcs, [pc]: { ...base.pcs[pc], ...over } } }, wait,
    });
    const offline = async (shown, { pcs }) => {
      await shown.waitForTimeout(600);
      pcs.mercy.online = false;
      pcs.mercy.drop();
    };
    /** A topic that was read and fails afterwards. */
    const broken = async (shown, { pcs }) => {
      await shown.waitForTimeout(400);
      Object.defineProperty(pcs.mercy.options.topics, TOPIC[page], { configurable: true, get() { throw { code: 'failed', msg: 'Something went wrong on mercy.', extra: {} }; } });
      pcs.mercy.drop();
      await shown.waitForTimeout(900);
    };
    Object.assign(found, {
      [`${page}:filled`]: from(page),
      [`${page}:loading`]: page === 'sound' ? from('sound-loading') : open('mercy', { topics: { ...mercy.topics, [TOPIC[page]]: undefined } }),
      [`${page}:empty`]: from(`${page}-empty`),
      [`${page}:error`]: page === 'sound' ? from('sound-error') : page === 'cameras' ? from('cameras-error') : open('mercy', {}, broken, 900),
      [`${page}:offline`]: page === 'drives' ? from('drives-offline') : open('mercy', {}, offline),
      [`${page}:locked`]: page === 'drives' ? from('drives-locked') : open('mercy', { unlocked: false }),
      [`${page}:shared`]: open('girni'),
      [`${page}:no-desktop`]: open('mercy', { caps: { ...mercy.caps, desktop: false, gnome: false } }),
    });
  }
  return found;
}
