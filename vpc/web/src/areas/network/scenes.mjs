// The pages under Network, their sheets and states, with the longest texts that can come (ui-shell.md 2.1).
import { cabledNet, containers, firewall, girniNet, girniSaved, history, net, netuse, ports, saved, speedRows, wifi, result } from './scene-data.mjs';

const speedIdle = { phase: 'idle', mbps: 0, bytes: 0 };
const acts = {
  'net.firewall.status': firewall, 'net.ports': ports, 'net.history': history, 'speed.history': speedRows, 'net.public_ip': { ip: '2405:201:d011:f07f:6abd:1f9:b97b:d346', colo: 'MAA' },
  'net.ping': { host: 'x', sent: 5, received: 5, loss_pct: 0, avg_ms: 19.4, min_ms: 18, max_ms: 20 }, 'net.wifi.share': { password: 'a-very-long-password-of-the-network-1234567890', qr: 'WIFI:T:WPA;S:Home;P:abc;;' },
};
const topics = { net, wifi, net_saved: saved, netuse, speed: speedIdle, containers };
const girni = { topics: { ...topics, net: girniNet, net_saved: girniSaved }, acts, caps: { wifi: false, warp: false, docker: true } };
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
const none = { topics: { ...topics, net: { ...net, devices: [], wifi: { ...net.wifi, ssid: null } }, wifi: { rows: [] }, net_saved: { rows: [], hosts: [] }, netuse: { apps: [], other: { up_bps: 0, down_bps: 0 } } }, acts: { ...acts, 'net.ports': { rows: [] }, 'net.history': { since: null, rows: [] }, 'speed.history': { rows: [] }, 'net.firewall.status': { active: true, default_in: 'deny', ssh_allowed: true, rules: [], would_close: [] } } };
const off = (topic) => ({ topics: { ...topics, [topic]: undefined } });

export const scenes = [
  { name: 'wifi', set: at('mercy', 'wifi') },
  { name: 'wifi-cabled', set: at('mercy', 'wifi', { mercy: { topics: { ...topics, net: cabledNet }, acts, caps: { wifi: true } } }) },
  { name: 'wifi-none', set: at('mercy', 'wifi', { mercy: none }) },
  { name: 'wifi-loading', set: at('mercy', 'wifi', { mercy: { ...off('net'), acts } }) },
  { name: 'wifi-offline', set: at('mercy', 'wifi'), do: offline('mercy'), wait: 1800 },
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
];
