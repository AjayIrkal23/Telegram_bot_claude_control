/** What goes over `/ws/screen` and over the direct path (contracts 14.1). */
export type Held = 'view_only' | 'local_user' | 'face_guard';

export type FromPc =
  | { t: 'video'; codec: string; w: number; h: number; monitor: string; cursor: 'client' | 'frame' }
  | { t: 'pointer'; x: number; y: number }
  | { t: 'cursor'; png: string; hx: number; hy: number }
  | { t: 'presence'; local_input: boolean; idle_s: number | null; locked: boolean }
  | { t: 'control'; granted: boolean; reason: Held | null }
  | { t: 'clip'; text: string }
  | { t: 'path'; via: Path }
  | { t: 'error'; code: string; msg: string }
  | { t: 'closed'; reason: 'locked' | 'monitor_gone' | 'logout' | 'stopped' }
  | ({ t: 'rtc' } & RtcFields);

export type RtcFields = { type?: 'offer' | 'answer'; sdp?: string; mline?: number | null; candidate?: string };

/** The PC reads the first field to tell input from the rest, so `t` always stands first. */
export type ToPc =
  | { t: 'ack'; seq: number }
  | { t: 'keyframe' } | { t: 'pause' } | { t: 'resume' } | { t: 'copy' } | { t: 'release' } | { t: 'ping' }
  | { t: 'take_control' } | { t: 'give_control' }
  | ({ t: 'rate' } & Rate)
  | { t: 'mv'; x: number; y: number }
  | { t: 'btn'; b: number; down: boolean }
  | { t: 'wheel'; dx: number; dy: number; unit: WheelUnit }
  | { t: 'key'; code: string; down: boolean }
  | { t: 'tap'; code: string; mods?: string[] }
  | { t: 'text'; s: string } | { t: 'paste'; s: string }
  | { t: 'audio'; on: boolean }
  | ({ t: 'rtc' } & RtcFields);

export type WheelUnit = 'px' | 'line' | 'page';
export type Rate = { maxw: number; fps: number; kbit: number };

/** `relay`: through the server, on the socket. `direct`: between the two devices. */
export type Path = 'direct' | 'relay';

export type Media = { kind: number; key: boolean; seq: number; data: Uint8Array<ArrayBuffer> };

/** A row of the topic `monitors`: places on the desk (contracts 10.4). */
export type Monitor = { id: string; name: string; x: number; y: number; w: number; h: number; primary: boolean };
