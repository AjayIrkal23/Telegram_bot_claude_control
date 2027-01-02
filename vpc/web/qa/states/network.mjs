// The pages of Network in every state that can be. A scene of src/areas/network/scenes.mjs stands where one shows the state
// already; the others are opened here from the fake PCs of the scene 'wifi'.
import { asking } from './system.mjs';

const PAGES = ['wifi', 'cable', 'addresses', 'vpn', 'hotspot', 'proxy', 'firewall', 'ports', 'usage', 'speed'];
/** Which topic a page waits for first, and so what "loading" and "error" mean on it. */
const FIRST = { wifi: 'net', cable: 'net', addresses: 'net', vpn: 'net', hotspot: 'net', proxy: 'net', usage: 'net', speed: 'speed' };
const ASKED = { firewall: 'net.firewall.status', ports: 'net.ports' };

export const impossible = {};

const go = (page, path) => page.evaluate((to) => { window.dispatchEvent(new PopStateEvent('popstate', { state: { path: to, depth: 1 } })); }, path);
const press = (page, name) => page.getByRole('button', { name, exact: typeof name === 'string' }).first().click();
const fill = (page, label, text) => page.getByLabel(label, { exact: true }).fill(text);

/** The questions of Network, each behind what opens it. Its forms are filled here: with nothing typed their buttons are grey, and no press types. */
function asks(from) {
  /**
   * `offers`: the one action of the network that this PC has, so that the other buttons of the page are not pressed once more.
   * Not every page of Network asks for the unlock by itself: the PC is unlocked at its firewall, and the page is opened then.
   */
  const unlocked = (offers, set, then) => {
    const state = asking({ ...set, path: [set.path[0], 'settings', 'firewall'] }, async (page, world) => {
      await go(page, set.path);
      await page.waitForTimeout(500);
      await then?.(page, world);
    });
    return Object.assign(async (page, world) => {
      const pc = world.pcs[set.path[0]];
      pc.options.actions = pc.options.actions.filter(({ id }) => !id.startsWith('net.') || [offers, 'net.firewall.status'].includes(id));
      pc.drop();
      await page.waitForTimeout(1500);
      await state(page, world);
    }, state);
  };
  /** A form on a page of many buttons: it alone is new there, so the others are not pressed once more. */
  const form = (set, then) => Object.assign(asking(set, then, false), { again: false });
  const girni = from('firewall').set.pcs.girni;
  // girni with a hotspot that runs, on a Wi-Fi stick beside its own cable. Its own network and address: nothing of mercy's.
  const stick = { enabled: true, iface: 'wlx00e04c680002', ssid: null, signal: null, bitrate: null, freq: null };
  const hotspot = { ...girni, caps: { ...girni.caps, wifi: true }, topics: { ...girni.topics, net: { ...girni.topics.net, wifi: stick, hotspot: { active: true, ssid: 'girni-hotspot' } } } };
  return {
    'wifi:ask-share': unlocked('net.wifi.share', from('wifi').set, (page) => press(page, /^Guest.*Joined by itself/)),
    'wifi:ask-join': form(from('wifi-join').set, async (page, world) => {
      await from('wifi-join')(page, world);
      await fill(page, 'Name of the network', 'Office');
      await fill(page, 'Password', 'a long pass word');
    }),
    'addresses:ask-mac': unlocked('net.mac.set', from('mac-sheet').set, from('mac-sheet')),
    // Without a question on his own PC, with one on a PC that others use.
    'addresses:ask-ipv6': unlocked('net.ipv6.set', from('addresses-girni').set),
    'addresses:ask-hosts': form(from('addresses').set, async (page) => {
      await fill(page, 'Address', '192.168.1.20');
      await fill(page, 'Name', 'printer');
    }),
    'vpn:ask-import': unlocked('net.vpn.import', from('vpn-import').set, from('vpn-import')),
    'hotspot:ask-start': form(from('hotspot-cabled').set, (page) => fill(page, 'Password (at least 8)', 'a long pass word')),
    'hotspot:ask-stop': unlocked('net.hotspot.stop', { ...from('hotspot-on').set, path: ['girni', 'settings', 'hotspot'], pcs: { girni: hotspot } }),
    'firewall:ask-rule': form({ ...from('firewall').set, path: ['mercy', 'settings', 'firewall'] }, async (page) => {
      await fill(page, 'Port', '8080');
      await fill(page, 'Only from (address or network, empty for all)', '192.168.1.0/24');
    }),
    'speed:ask': asking(from('speed-girni').set, undefined, false),
  };
}

export function states(from) {
  const base = from('wifi').set;
  const nothing = async () => {};
  /** `page` of `pc`, with `over` on the options of that PC, then `then`. */
  const open = (pc, page, over = {}, then = nothing, wait = 600) => Object.assign((...args) => then(...args), {
    set: { door: 'tg', path: [pc, 'settings', page], pcs: { ...base.pcs, [pc]: { ...base.pcs[pc], ...over } } }, wait,
  });
  const offline = async (page, { pcs }) => {
    await page.waitForTimeout(600);
    pcs.mercy.online = false;
    pcs.mercy.drop();
  };
  /** A topic that was read and fails afterwards. */
  const broken = (topic) => async (page, { pcs }) => {
    await page.waitForTimeout(400);
    Object.defineProperty(pcs.mercy.options.topics, topic, { configurable: true, get() { throw { code: 'failed', msg: 'Something went wrong on mercy.', extra: {} }; } });
    pcs.mercy.drop();
    await page.waitForTimeout(900);
  };
  const mercy = base.pcs.mercy;
  const topicsWithout = (topic) => ({ ...mercy, topics: { ...mercy.topics, [topic]: undefined } });
  const acting = (act, run) => ({ ...mercy, acts: { ...mercy.acts, [act]: run } });
  const never = () => new Promise(() => {});
  const fails = (msg) => () => { throw { code: 'failed', msg, extra: {} }; };
  const found = asks(from);
  for (const page of PAGES) {
    Object.assign(found, {
      [`${page}:loading`]: open('mercy', page, ASKED[page] ? acting(ASKED[page], never) : topicsWithout(FIRST[page])),
      [`${page}:offline`]: open('mercy', page, {}, offline, 2600),          // with the strip "Reconnecting…", which comes within 2 s
      [`${page}:locked`]: open('mercy', page, { unlocked: false }),
      [`${page}:shared`]: open('girni', page),
      [`${page}:no-desktop`]: open('mercy', page, { caps: { ...mercy.caps, desktop: false, gnome: false } }),
      [`${page}:error`]: ASKED[page] ? open('mercy', page, acting(ASKED[page], fails('This could not be read.')))
        : open('mercy', page, {}, broken(FIRST[page]), 900),
    });
  }
  Object.assign(found, {
    'wifi:filled': from('wifi'),
    'wifi:loading': from('wifi-loading'),
    'wifi:empty': from('wifi-none'),
    'wifi:error': from('wifi-error'),
    'wifi:offline': from('wifi-offline'),
    'wifi:locked': from('wifi-locked'),
    'wifi:shared': from('wifi-girni'),
    'cable:filled': from('cable'),
    'cable:empty': open('mercy', 'cable', { topics: { ...mercy.topics, net: { ...mercy.topics.net, devices: mercy.topics.net.devices.filter((d) => d.type !== 'ethernet') } } }),
    'cable:shared': from('cable-girni'),
    'addresses:filled': from('addresses'),
    'addresses:empty': open('mercy', 'addresses', { topics: from('wifi-none').set.pcs.mercy.topics }),
    'addresses:shared': from('addresses-girni'),
    'vpn:filled': from('vpn'),
    'vpn:empty': from('vpn-none'),
    'hotspot:filled': from('hotspot'),
    'hotspot:empty': open('girni', 'hotspot'),
    'proxy:filled': from('proxy'),
    'proxy:empty': open('mercy', 'proxy', { topics: { ...mercy.topics, net: { ...mercy.topics.net, proxy: null } } }),
    'firewall:filled': from('firewall'),
    'firewall:empty': from('firewall-empty'),
    'firewall:error': from('firewall-error'),
    'firewall:locked': from('firewall-locked'),
    'ports:filled': from('ports'),
    'ports:empty': from('ports-empty'),
    'ports:error': from('ports-error'),
    'ports:locked': from('ports-locked'),
    'usage:filled': from('usage'),
    'usage:empty': from('usage-empty'),
    'usage:shared': from('usage-girni'),
    'usage:locked': from('usage-locked'),
    'speed:filled': from('speed'),
    'speed:empty': from('speed-none'),
    'speed:shared': from('speed-girni'),
  });
  return found;
}
