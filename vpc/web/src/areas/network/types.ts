/** What the topics and queries of the network send (contracts 10.3, 10.4). */
export type Device = {
  iface: string; type: string; state: string; connection: string | null; uuid: string | null; mac: string | null; speed_mbps: number | null;
  rx_bps: number | null; tx_bps: number | null; ip4: string | null; ip6: string | null; gateway: string | null; dns: string[]; uplink: boolean; readonly?: boolean;
};
export type Proxy = { mode: 'none' | 'manual' | 'auto'; http: string; https: string; socks: string; url: string };
export type Net = {
  devices: Device[];
  wifi: { enabled: boolean; iface: string; ssid: string | null; signal: number | null; bitrate: number | null; freq: number | null } | null;
  connectivity: string; warp: string | null; proxy: Proxy | null; hotspot: { active: boolean; ssid: string | null };
};
export type Network = { ssid: string; ssid_b64: string; signal: number; security: string; freq: number; saved_uuid: string | null; active: boolean };
export type Saved = {
  uuid: string; name: string; type: 'wifi' | 'ethernet' | 'vpn' | 'wireguard'; autoconnect: boolean; priority: number; active: boolean; device: string | null;
  metered: string; ipv4: { method: string; address?: string; prefix?: number; gateway?: string; dns: string[]; auto_dns: boolean }; ipv6: { method: string }; mac: string;
};
/** `hosts_more`: how many entries of the hosts file the PC left out, because a message holds only so many. */
export type SavedList = { rows: Saved[]; hosts: { ip: string; name: string }[]; hosts_more?: number };

export type Rule = { op: 'allow' | 'deny'; port: number | string; proto: string; from: string };
export type Firewall = {
  active: boolean; default_in: string; rules: Rule[]; ssh_allowed: boolean; would_close: { port: number; proto: string; process: string }[];
};
export type PortRow = { proto: string; addr: string; port: number; process: string; pid: number | null; user: string };
export type Published = { rows: { id: string; name: string; ports: string[] }[] };

export type Use = { apps: { name: string; kind: string; up_bps: number; down_bps: number; sockets: number }[]; other: { up_bps: number; down_bps: number } };
export type History = { since: number | null; rows: { start: number; rx: number; tx: number }[] };

export type Result = {
  time: number; iface: string | null; link: string | null; colo: string | null; idle_ms: number; jitter_ms: number; loss_pct: number | null;
  down_mbps: number; up_mbps: number; loaded_down_ms: number | null; loaded_up_ms: number | null; bytes_down: number; bytes_up: number;
  /** What else crossed the PC's port before and during the test, in Mbit/s. */
  other_down_mbps?: number | null; other_up_mbps?: number | null;
};
export type SpeedState = { phase: 'idle' | 'ping' | 'down' | 'up' | 'done'; mbps: number; bytes: number; result?: Result };
export type Ping = { host: string; sent: number; received: number; loss_pct: number; avg_ms: number | null; min_ms: number | null; max_ms: number | null };
