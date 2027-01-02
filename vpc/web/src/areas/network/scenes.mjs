// The pages under Network, their sheets and states, with the longest texts that can come (ui-shell.md 2.1).
import {
  cabledNet, cableStates, containers, firewall, girniNet, girniSaved, history, manyHosts, manyNetworks, manyPorts, net, netuse, ports, saved, shutSsh, speedRows,
  wifi, result,
} from './scene-data.mjs';

const speedIdle = { phase: 'idle', mbps: 0, bytes: 0 };
const acts = {
  'net.firewall.status': firewall, 'net.ports': ports, 'net.history': history, 'speed.history': speedRows, 'net.public_ip': { ip: '2405:201:d011:f07f:6abd:1f9:b97b:d346', colo: 'MAA' },
  'net.ping': ({ host }) => ({ host, sent: 5, received: 5, loss_pct: 0, avg_ms: 19.4, min_ms: 18, max_ms: 20 }), 'net.wifi.share': { password: 'a-very-long-password-of-the-network-1234567890', qr: 'WIFI:T:WPA;S:Home;P:abc;;' },
};
const topics = { net, wifi, net_saved: saved, netuse, speed: speedIdle, containers };
const girniActs = { ...acts, 'net.public_ip': { ip: '2405:201:d011:f07f::c0a8:1d85', colo: 'MAA' } };      // its own address, never mercy's
const girni = { topics: { ...topics, net: girniNet, net_saved: girniSaved }, acts: girniActs, caps: { wifi: false, warp: false, docker: true } };
const pcs = (over = {}) => ({ mercy: { topics, acts, caps: { wifi: true, warp: true, docker: true }, ...over.mercy }, girni: { ...girni, ...over.girni } });
const at = (pc, id, over) => ({ door: 'tg', path: [pc, 'settings', id], pcs: pcs(over) });
const button = (page, name) => page.getByRole('button', { name, exact: typeof name === 'string' }).first();
const tap = (name) => async ({ page }) => { await button(page, name).click(); await page.waitForTimeout(350); };
const offline = (pc) => async ({ page, pcs: fakes }) => { await page.waitForTimeout(600); fakes[pc].online = false; fakes[pc].drop(); };
/** The topic answers with an error from the next time it is asked. */
const broken = (topic, msg) => async ({ page, pcs: fakes }) => {
  await page.waitForTimeout(400);
  Object.defineProperty(fakes.mercy.options.topics, topic, { configurable: true, get() { throw { code: 'failed', msg, extra: {} }; } });
  fakes.mercy.drop();
  await page.waitForTimeout(900);
};
const none = { topics: { ...topics, net: { ...net, devices: [], connectivity: 'none', wifi: { ...net.wifi, ssid: null } }, wifi: { rows: [] }, net_saved: { rows: [], hosts: [] }, netuse: { apps: [], other: { up_bps: 0, down_bps: 0 } } }, acts: { ...acts, 'net.ports': { rows: [] }, 'net.history': { since: null, rows: [] }, 'speed.history': { rows: [] }, 'net.firewall.status': { active: true, default_in: 'deny', ssh_allowed: true, rules: [], would_close: [] } } };
const off = (topic) => ({ topics: { ...topics, [topic]: undefined } });
/** A port whose rates move, so that the course of a minute is there to be seen. */
const moving = () => {
  let turn = 0;
  return () => {
    turn += 1;
    return { ...net, devices: net.devices.map((d) => (d.uplink ? { ...d, rx_bps: (2 + Math.sin(turn / 3)) * 1e6, tx_bps: (1 + Math.cos(turn / 4) / 2) * 3e5 } : d)) };
  };
};
/** In Telegram, before the unlock: what only looks goes on, the rest asks for the PIN. */
const locked = (id) => at('mercy', id, { mercy: { topics, acts, caps: { wifi: true, warp: true, docker: true }, unlocked: false } });
const pick = (text, name) => async ({ page }) => {
  await page.getByLabel('VPN file').setInputFiles({ name, mimeType: 'text/plain', buffer: Buffer.from(text) });
  await page.waitForTimeout(450);
};
const crowded = { ...girniActs, 'net.firewall.status': { ...firewall, would_close: manyPorts }, 'net.ports': { rows: manyPorts.map((one) => ({ ...one, addr: '0.0.0.0', pid: 4711, user: 'docketrun' })) } };
const fill = (page, label, text) => page.getByLabel(label, { exact: typeof label === 'string' }).fill(text);
const seen = (name) => async ({ page }) => { await button(page, name).scrollIntoViewIfNeeded(); await page.waitForTimeout(200); };
const ping = async ({ page }) => {
  await fill(page, 'Name or address', 'a-very-long-host-name-of-a-printer-in-the-second-room.office.internal');
  await button(page, 'Ping').click();
  await page.waitForTimeout(400);
};

export const scenes = [
  { name: 'wifi', set: at('mercy', 'wifi') },
  { name: 'wifi-cabled', set: at('mercy', 'wifi', { mercy: { topics: { ...topics, net: cabledNet }, acts, caps: { wifi: true } } }) },
  { name: 'wifi-none', set: at('mercy', 'wifi', { mercy: none }) },
  { name: 'wifi-loading', set: at('mercy', 'wifi', { mercy: { ...off('net'), acts } }) },
  { name: 'wifi-offline', set: at('mercy', 'wifi'), do: offline('mercy'), wait: 2600 },
  { name: 'wifi-error', set: at('mercy', 'wifi'), do: broken('net', 'NetworkManager does not answer, and it says why in a very long line of its own words.'), wait: 1200 },
  { name: 'wifi-girni', set: at('girni', 'wifi') },
  { name: 'wifi-saved-sheet', set: at('mercy', 'wifi'), do: async ({ page }) => { await page.getByRole('button', { name: /^Guest.*Joined by itself/ }).click(); await page.waitForTimeout(350); await button(page, 'Show password').click(); await page.waitForTimeout(400); } },
  { name: 'wifi-join', set: at('mercy', 'wifi'), do: tap('Join a hidden network') },
  { name: 'cable', set: at('mercy', 'cable') },
  { name: 'cable-girni', set: at('girni', 'cable') },
  { name: 'addresses', set: at('mercy', 'addresses') },
  { name: 'addresses-girni', set: at('girni', 'addresses') },
  { name: 'address-sheet', set: at('mercy', 'addresses'), do: async ({ page }) => { await page.getByRole('button', { name: /^Change the address of/ }).first().click(); await page.getByRole('tab', { name: 'Manual' }).click(); await page.waitForTimeout(350); } },
  { name: 'dns-sheet', set: at('mercy', 'addresses'), do: async ({ page }) => { await page.getByRole('button', { name: /^Change the DNS servers of/ }).first().click(); await page.getByRole('tab', { name: 'Own servers' }).click(); await page.waitForTimeout(350); } },
  { name: 'mac-sheet', set: at('mercy', 'addresses'), do: async ({ page }) => { await page.getByRole('button', { name: /^Change the hardware address of/ }).first().click(); await page.getByRole('tab', { name: 'Own' }).click(); await page.waitForTimeout(350); } },
  { name: 'vpn', set: at('mercy', 'vpn') },
  { name: 'vpn-none', set: at('mercy', 'vpn', { mercy: none }) },
  { name: 'hotspot', set: at('mercy', 'hotspot') },
  { name: 'hotspot-cabled', set: at('mercy', 'hotspot', { mercy: { topics: { ...topics, net: cabledNet }, acts, caps: { wifi: true } } }) },
  { name: 'proxy', set: at('mercy', 'proxy') },
  { name: 'proxy-automatic', set: at('mercy', 'proxy', { mercy: { topics: { ...topics, net: { ...net, proxy: { ...net.proxy, mode: 'auto', url: 'http://proxy.example.internal/settings-of-the-whole-office.pac' } } }, acts } }) },
  { name: 'firewall', set: at('girni', 'firewall') },
  { name: 'firewall-empty', set: at('mercy', 'firewall', { mercy: none }) },
  { name: 'firewall-error', set: at('mercy', 'firewall', { mercy: { topics, acts: { ...acts, 'net.firewall.status': () => { throw { code: 'failed', msg: 'The firewall does not say how it is.', extra: {} }; } } } }) },
  { name: 'ports', set: at('girni', 'ports') },
  { name: 'ports-empty', set: at('mercy', 'ports', { mercy: none }) },
  { name: 'usage', set: at('mercy', 'usage') },
  { name: 'usage-girni', set: at('girni', 'usage') },
  { name: 'usage-empty', set: at('mercy', 'usage', { mercy: none }) },
  { name: 'speed', set: at('mercy', 'speed') },
  { name: 'speed-none', set: at('mercy', 'speed', { mercy: none }) },
  { name: 'speed-running', set: at('mercy', 'speed', { mercy: { topics: { ...topics, speed: { phase: 'down', mbps: 943.4, bytes: 1.4 * 1024 ** 3 } }, acts, caps: { wifi: true } } }) },
  { name: 'speed-other', set: at('mercy', 'speed', { girni: { topics: { ...girni.topics, speed: { phase: 'up', mbps: 41.2, bytes: 20_000_000 } }, acts } }) },
  { name: 'speed-done', set: at('mercy', 'speed', { mercy: { topics: { ...topics, speed: { phase: 'done', mbps: 943.4, bytes: 1, result } }, acts, caps: { wifi: true } } }) },
  { name: 'speed-busy', set: at('mercy', 'speed', { mercy: { topics, acts: { ...acts, 'speed.history': { rows: [{ ...result, other_down_mbps: 412.5, other_up_mbps: 38.2 }] } }, caps: { wifi: true } } }) },
  { name: 'wifi-windows', set: at('mercy', 'wifi', { mercy: { topics, acts, caps: { wifi: true }, system: 'windows' } }) },
  { name: 'wifi-scan', set: at('mercy', 'wifi'), do: tap('Scan'), wait: 300 },
  { name: 'wifi-locked', set: locked('wifi') },
  { name: 'addresses-other', set: at('mercy', 'addresses'), do: async ({ page }) => { await page.getByRole('button', { name: /^Wired connection to the office switch.*Manual/ }).click(); await page.waitForTimeout(450); } },
  {
    name: 'address-wrong', set: at('mercy', 'addresses'),
    do: async ({ page }) => {
      await page.getByRole('button', { name: /^Change the address of/ }).first().click();
      await page.getByRole('tab', { name: 'Manual' }).click();
      await page.getByRole('dialog').getByLabel('Address', { exact: true }).fill('192.168.1.999');
      await page.waitForTimeout(350);
    },
  },
  { name: 'vpn-import', set: at('mercy', 'vpn'), do: pick('[Interface]\n', 'the-wireguard-file-of-the-second-office-in-the-city.conf') },
  { name: 'vpn-import-wrong', set: at('mercy', 'vpn'), do: pick('x'.repeat(300 * 1024), 'not a vpn file at all.conf') },
  { name: 'hotspot-off', set: at('mercy', 'hotspot', { mercy: { topics: { ...topics, net: { ...cabledNet, wifi: { ...net.wifi, enabled: false } } }, acts, caps: { wifi: true } } }) },
  { name: 'usage-course', set: { ...at('mercy', 'usage'), pcs: pcs({ mercy: { topics: { ...topics, net: moving() }, acts, caps: { wifi: true } } }) } },
  { name: 'usage-locked', set: locked('usage') },
  { name: 'firewall-locked', set: locked('firewall') },
  { name: 'ports-locked', set: locked('ports') },
  { name: 'speed-history-error', set: at('mercy', 'speed', { mercy: { topics, acts: { ...acts, 'speed.history': () => { throw { code: 'failed', msg: 'The list of earlier tests cannot be read.', extra: {} }; } }, caps: { wifi: true } } }) },
  { name: 'settings-values', set: { door: 'tg', path: ['mercy', 'settings'], pcs: pcs() } },
  // What no other scene reaches: the switch that turns Wi-Fi on, a hotspot that runs, lists that failed, the quick switch.
  { name: 'wifi-off', set: at('mercy', 'wifi', { mercy: { topics: { ...topics, net: { ...cabledNet, wifi: { ...net.wifi, enabled: false, ssid: null } } }, acts, caps: { wifi: true } } }) },
  { name: 'hotspot-on', set: at('mercy', 'hotspot', { mercy: { topics: { ...topics, net: { ...cabledNet, hotspot: { active: true, ssid: 'mercy-hotspot' } } }, acts, caps: { wifi: true } } }) },
  { name: 'usage-history-error', set: at('mercy', 'usage', { mercy: { topics, acts: { ...acts, 'net.history': () => { throw { code: 'failed', msg: 'The record of the traffic cannot be read.', extra: {} }; } }, caps: { wifi: true } } }) },
  { name: 'ports-error', set: at('girni', 'ports', { girni: { ...girni, acts: { ...girni.acts, 'net.ports': () => { throw { code: 'failed', msg: 'The list of open ports cannot be read.', extra: {} }; } } } }) },
  { name: 'wifi-quick', set: { door: 'tg', path: ['mercy', 'overview'], pcs: pcs({ mercy: { topics: { ...topics, net: cabledNet }, acts, caps: { wifi: true } } }) } },
  { name: 'speed-girni', set: at('girni', 'speed') },
  // A PC without NetworkManager (an Ubuntu Server): these pages only show.
  ...['wifi', 'cable', 'addresses', 'vpn', 'hotspot'].map((id) => ({ name: `${id}-networkd`, set: at('mercy', id, { mercy: { topics, acts, caps: { wifi: true, warp: true, nm: false } } }) })),
  { name: 'wifi-many', set: at('mercy', 'wifi', { mercy: { topics: { ...topics, wifi: manyNetworks }, acts } }), do: seen('Show all 42') },
  { name: 'wifi-join-short', set: at('mercy', 'wifi'), do: async (now) => { await tap('Join a hidden network')(now); await fill(now.page, 'Name of the network', 'Office'); await fill(now.page, 'Password', 'abc'); } },
  { name: 'cable-states', set: at('mercy', 'cable', { mercy: { topics: { ...topics, net: cableStates }, acts } }) },
  { name: 'addresses-hosts', set: at('mercy', 'addresses', { mercy: { topics: { ...topics, net_saved: manyHosts }, acts } }), do: seen('Add an entry') },
  { name: 'vpn-import-lost', set: at('mercy', 'vpn'), do: async (now) => { await now.page.evaluate(() => { File.prototype.arrayBuffer = () => Promise.reject(new DOMException('gone', 'NotReadableError')); }); await pick('[Interface]', 'office.conf')(now); } },
  { name: 'vpn-turning', set: at('mercy', 'vpn'), do: async ({ page }) => { await page.getByRole('switch', { name: 'VPN office' }).click(); await page.waitForTimeout(500); } },
  { name: 'proxy-turning', set: at('mercy', 'proxy'), do: async ({ page }) => { await page.getByRole('tab', { name: 'Automatic' }).click(); await page.waitForTimeout(300); } },
  { name: 'firewall-ssh-out', set: at('mercy', 'firewall', { mercy: { topics, acts: { ...acts, 'net.firewall.status': shutSsh } } }) },
  { name: 'firewall-many', set: at('girni', 'firewall', { girni: { ...girni, acts: crowded } }), do: seen('Show all 170') },
  { name: 'firewall-question', set: { ...at('girni', 'firewall', { girni: { ...girni, acts: crowded } }), door: 'web' }, do: async ({ page }) => { await page.getByRole('switch', { name: 'Firewall' }).click(); await page.waitForTimeout(400); } },
  { name: 'firewall-allow', set: { ...at('mercy', 'firewall'), door: 'web' }, do: async ({ page }) => { await fill(page, 'Port', '8080'); await fill(page, /^Only from/, '2405:201:d011:f07f::/64'); await button(page, 'Allow').click(); await page.waitForTimeout(400); } },
  { name: 'ports-ping', set: at('girni', 'ports', { girni: { ...girni, acts: crowded } }), do: ping },
  { name: 'ports-pinging', set: at('girni', 'ports', { girni: { ...girni, acts: { ...crowded, 'net.ping': () => new Promise(() => {}) } } }), do: ping },
  ...['wifi', 'firewall', 'ports', 'usage', 'speed'].map((id) => ({ name: `${id}-door`, set: { ...locked(id), door: 'web' } })),
];
