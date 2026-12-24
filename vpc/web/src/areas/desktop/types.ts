// What the topics and queries of the desktop send (contracts 10.3 and 10.4).
export type Mode = { id: string; w: number; h: number; hz: number; scales: number[] };
export type Monitor = {
  connector: string; vendor: string; product: string; serial: string; name: string; modes: Mode[]; mode: string | null;
  x: number; y: number; scale: number; transform: number; primary: boolean; enabled: boolean; mirror_of?: string;
};
export type Displays = {
  serial: number | null; monitors: Monitor[]; layout_mode: number;
  /** Only after the unlock: the two quick switches, and a mark of the settings of the panel that was asked about. */
  night?: boolean | null; dnd?: boolean | null; settings_rev?: string | null;
};
export type App = { id: string; name: string; running: boolean; autostart: boolean };
export type Win = { id: number; title: string; app: string; pid: number; monitor: number; focused: boolean; minimized: boolean };
export type Permissions = {
  portal: { app: string; table: string; id: string; allow: boolean }[];
  snap: { snap: string; plug: string; connected: boolean }[];
};
export type Guard = {
  state: string; reason: string | null; since: number | null; paused_until: number | null; camera: string | null;
  faces: { name: string; score: number }[];
};
