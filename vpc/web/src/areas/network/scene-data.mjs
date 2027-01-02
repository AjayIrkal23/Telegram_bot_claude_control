// What the two PCs send to the network pages in pictures: the longest names that can come, as strangers choose them.
const GB = 1024 ** 3;
const MB = 1024 ** 2;
const day = (n) => Math.round(Date.now() / 1000) - n * 86400;

const LONG = 'A network with a very long name of thirty two <b>';
const port = (over) => ({
  iface: 'wlp13s0', type: 'wifi', state: 'connected', connection: LONG, uuid: 'u-home', mac: 'AA:BB:CC:00:00:01', speed_mbps: null, rx_bps: 2.1 * MB, tx_bps: 0.3 * MB,
  ip4: '192.168.29.12/24', ip6: '2405:201:d011:f07f:6abd:01f9:0b97b:d346/64', gateway: '192.168.29.1', dns: ['192.168.29.1', '2405:201:d011:f07f::c0a8:1d01'], uplink: true, readonly: false, ...over,
});

export const net = {
  devices: [port({}), port({ iface: 'enp12s0', type: 'ethernet', state: 'unavailable', connection: null, uuid: null, uplink: false, ip4: null, ip6: null, gateway: null, dns: [] })],
  wifi: { enabled: true, iface: 'wlp13s0', ssid: LONG, signal: 75, bitrate: 1170, freq: 5180 }, connectivity: 'full', warp: 'disconnected',
  proxy: { mode: 'manual', http: 'a-proxy-with-a-very-long-host-name.example.internal:65535', https: '', socks: '', url: '' }, hotspot: { active: false, ssid: null },
};
export const girniNet = {
  ...net, wifi: null, warp: null,
  devices: [port({ iface: 'eth0', type: 'ethernet', connection: 'Wired connection to the office switch', uuid: 'u-wired', ip4: '192.168.29.133/24', speed_mbps: 1000 }),
    port({ iface: 'enx00e04c680001', type: 'ethernet', state: 'disconnected', connection: null, uuid: null, uplink: false, ip4: null, ip6: null, gateway: null, dns: [] })],
};
export const cabledNet = { ...net, devices: [port({}), port({ iface: 'enp12s0', type: 'ethernet', connection: 'Office', uuid: 'u-wired', speed_mbps: 2500 })] };

export const wifi = {
  rows: [
    { ssid: LONG, ssid_b64: 'YQ', signal: 100, security: 'WPA2 WPA3', freq: 5180, saved_uuid: 'u-home', active: true },
    { ssid: 'Guest', ssid_b64: 'Yg', signal: 61, security: 'WPA2', freq: 2417, saved_uuid: 'u-cafe', active: false },
    { ssid: 'Office 802.1X', ssid_b64: 'Yw', signal: 40, security: 'WPA2 802.1X', freq: 2437, saved_uuid: null, active: false },
    { ssid: 'Open', ssid_b64: 'ZA', signal: 12, security: '', freq: 2462, saved_uuid: null, active: false },
  ],
};

const conn = (over) => ({
  uuid: 'u-home', name: LONG, type: 'wifi', autoconnect: true, priority: 0, active: true, device: 'wlp13s0', metered: 'unknown',
  ipv4: { method: 'auto', dns: [], auto_dns: true }, ipv6: { method: 'auto' }, mac: '', ...over,
});
export const saved = {
  rows: [conn({}), conn({ uuid: 'u-cafe', name: 'Guest', active: false, device: null }), conn({ uuid: 'u-wired', name: 'Wired connection to the office switch', type: 'ethernet', active: false, device: null, ipv4: { method: 'manual', address: '192.168.1.17', prefix: 24, gateway: '192.168.1.1', dns: ['8.8.8.8'], auto_dns: false } }),
    conn({ uuid: 'u-vpn', name: 'a-vpn-profile-with-a-long-name', type: 'wireguard', active: false, device: null }), conn({ uuid: 'u-vpn2', name: 'office', type: 'vpn', active: true, device: 'tun0' })],
  hosts: [{ ip: '127.0.0.1', name: 'localhost' }, { ip: '2405:201:d011:f07f:6abd:1f9:b97b:d346', name: 'a-very-long-host-name-of-a-printer-in-the-second-room.office.internal' }, { ip: '192.168.1.9', name: 'nas' }],
};

export const girniSaved = {
  rows: [conn({ uuid: 'u-wired', name: 'Wired connection to the office switch', type: 'ethernet', device: 'eth0', ipv4: { method: 'manual', address: '192.168.29.133', prefix: 24, gateway: '192.168.29.1', dns: ['8.8.8.8'], auto_dns: false } })],
  // As on girni: the same line several times over, and the names that the system writes itself.
  hosts: [{ ip: '127.0.0.1', name: 'localhost' }, { ip: '127.0.0.1', name: 'docketrun-ESC4000A-E10' }, { ip: '127.0.0.1', name: 'docketrun-ESC4000A-E10' }, { ip: '::1', name: 'ip6-localhost' }, { ip: 'ff02::1', name: 'ip6-allnodes' }],
};

export const firewall = {
  active: false, default_in: 'deny', ssh_allowed: true,
  rules: [{ op: 'allow', port: 22, proto: 'tcp', from: '2405:201:d011:f07f::/64' }, { op: 'deny', port: 'proto tcp from any to 192.168.29.133 port 5900:5903', proto: '', from: '' }],
  would_close: [{ port: 3000, proto: 'tcp', process: 'node' }, { port: 11434, proto: 'tcp', process: 'ollama' }, { port: 14286, proto: 'tcp', process: 'DOCKET-Flask_Application-5001' }],
};
export const ports = {
  rows: Array.from({ length: 24 }, (_, i) => ({ proto: i % 3 ? 'tcp' : 'udp', addr: i % 2 ? '2405:201:d011:f07f::1' : '0.0.0.0', port: 3000 + i, process: i % 5 ? 'DOCKET-Flask_Application-5001' : '', pid: i % 5 ? 4000 + i : null, user: 'docketrun' })),
};
/** As many as girni really has, where most programs of others stand open. */
export const manyPorts = Array.from({ length: 170 }, (_, i) => ({ port: 1024 + i * 97, proto: i % 4 ? 'tcp' : 'udp', process: i % 5 ? 'DOCKET-Flask_Application-5001' : '' }));
export const shutSsh = { ...firewall, ssh_allowed: false, rules: [{ op: 'deny', port: 22, proto: 'tcp', from: '' }, { op: 'allow', port: 22, proto: 'tcp', from: '' }], would_close: [] };
export const manyNetworks = {
  rows: [wifi.rows[0], { ssid: 'Airport Free', ssid_b64: 'Zg', signal: 88, security: 'OWE-TM', freq: 5180, saved_uuid: null, active: false },
    ...Array.from({ length: 40 }, (_, i) => ({ ssid: `Neighbour ${i + 1}`, ssid_b64: `n${i}`, signal: 80 - i, security: 'WPA2', freq: 2412, saved_uuid: null, active: false }))],
};
export const manyHosts = { ...saved, hosts: Array.from({ length: 500 }, (_, i) => ({ ip: '0.0.0.0', name: `ads-${i}.tracker.example` })), hosts_more: 119_500 };
/** Every state that a cable port can stand in. */
export const cableStates = {
  ...net,
  devices: [port({}), ...['connected', 'connecting (getting IP configuration)', 'connected (externally)', 'deactivating', 'connection failed', 'disconnected', 'unmanaged']
    .map((state, i) => port({ iface: `enp${i}s0`, type: 'ethernet', state, uplink: false, ip4: i ? null : '10.0.0.2/24', speed_mbps: i ? null : 1000, uuid: i > 3 ? null : `u-${i}`, readonly: [2, 6].includes(i) }))],
};
export const containers = {
  rows: [{ id: 'c1', name: 'cvat_server_with_a_very_long_container_name_1', image: '', state: 'running', status: 'Up', project: 'cvat', cpu: 1, mem: GB, ports: ['0.0.0.0:8080->80/tcp', '0.0.0.0:8070->8070/tcp', '127.0.0.1:5432->5432/tcp'] }],
};
export const netuse = {
  apps: [{ name: 'DOCKET-dataupload-sendviolationdata', kind: 'process', up_bps: 12 * MB, down_bps: 98 * MB, sockets: 40 }, { name: 'claude', kind: 'process', up_bps: 2048, down_bps: 4096, sockets: 42 },
    { name: 'cvat_server_with_a_very_long_container_name_1', kind: 'container', up_bps: 1000, down_bps: 999 * MB, sockets: 0 }],
  other: { up_bps: 1023 * 1024, down_bps: 1023 * 1024 },
};
export const history = {
  since: day(30), rows: Array.from({ length: 30 }, (_, i) => ({ start: day(29 - i), rx: (i + 1) * 4 * GB, tx: (i + 1) * 300 * MB })),
};
export const result = {
  time: day(0), iface: 'wlp13s0', link: 'Wi-Fi 5 GHz, 1170 Mbit/s', colo: 'MAA', idle_ms: 119.4, jitter_ms: 21.2, loss_pct: 2.5, down_mbps: 943.4, up_mbps: 65.9,
  loaded_down_ms: 380.5, loaded_up_ms: 120.1, bytes_down: 1.4 * GB, bytes_up: 0.3 * GB,
};
export const speedRows = { rows: [result, ...Array.from({ length: 6 }, (_, i) => ({ ...result, time: day(i + 1) }))] };
