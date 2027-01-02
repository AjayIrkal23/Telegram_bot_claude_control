/** What the topics of the devices send (contracts 10.4). */
export type BtDevice = {
  address: string; name: string; icon: string; paired: boolean; trusted: boolean; blocked?: boolean; connected: boolean; rssi: number | null; battery: number | null;
};
export type Bluetooth = { present: boolean; powered: boolean; discoverable: boolean; pairable: boolean; scanning: boolean; devices: BtDevice[] };

export type Endpoint = {
  ref: string; name: string; volume: number; balance?: number; mute: boolean; default: boolean; hardware?: boolean;
  ports: { ref: string; name: string; available: boolean }[]; port: string | null;
};
export type Stream = { index: number; app: string; sink: string; volume: number; mute: boolean };
export type Card = { ref: string; name: string; profile: string; profiles: { ref: string; name: string; available: boolean }[] };
export type Sound = { server: string; sinks: Endpoint[]; sources: Endpoint[]; streams: Stream[]; cards: Card[]; overamp: boolean };

export type Player = {
  player: string; name: string; status: string; title: string; artist: string; position_ms: number; length_ms: number; volume?: number | null;
  can: { next: boolean; previous: boolean; seek: boolean; pause: boolean };
};
export type Printer = { name: string; state: string; reason: string; default: boolean; jobs: { id: string; title: string; user: string; size: number }[] };
export type Camera = { id: string; name: string };
/** Where a file or folder lies; `b`: its bytes (b64u), when the name is no UTF-8 (contracts 10.3, files). */
export type Ref = { path: string; b?: string };
/** `kept`: what a save left beside a file, to be shown as `title`. */
export type FileEntry = { name: string; b?: string; type: 'dir' | 'file' | 'link' | 'other'; kept?: { of: string; title: string } };
/** A page of `files.list`, as far as the picker of a file to print reads it. */
export type Listing = { path: string; path_b?: string; parent: string | null; parent_b?: string; entries: FileEntry[]; total: number };
export type FilePlace = { id: string; path?: string };
export type Drive = {
  id: string; name: string; bus: string; size: number; fs: string; mounted_at: string | null; removable: boolean; ejectable: boolean; poweroff?: boolean; locked: boolean; system: boolean;
};
