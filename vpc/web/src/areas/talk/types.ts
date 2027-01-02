import type { VpcError } from '../../core/index.ts';
import type { Signal } from '../../core/net/peer.ts';
import type { PcName } from '../../core/types/pc.ts';

/** Whether he hears the room, and why not (SPEC talk 5.2). */
export type Room = 'on' | 'unseen' | 'muted' | 'mic_off';
/** Why the PC, or the app for it, ended a conversation (SPEC talk 5.5). */
export type Reason = 'ended' | 'ended_here' | 'device' | 'no_tone' | 'no_notice' | 'paused' | 'lost' | 'quiet' | 'moved' | 'failed';
export type Phase = 'ringing' | 'open' | 'paused' | 'waiting';

export type TalkState = {
  pc: PcName;
  step: 'asking' | 'calling' | Phase | 'over';
  room: Room;
  /** His own microphone. */
  muted: boolean;
  weak: boolean;
  /** The question "Still there?". */
  idle: boolean;
  since: number | null;
  /** Of the loudspeaker at the PC; null until it is said. */
  volume: number | null;
  speakerMuted: boolean;
  over?: Reason | 'refused' | 'no_microphone' | 'microphone_gone' | 'old_browser' | VpcError;
};

export type TalkDevice = { ref: string; name: string };
/** The topic `talk` (SPEC talk 5.1). */
export type TalkTopic = {
  ready: boolean;
  why: null | 'nobody' | 'none' | 'no_mic' | 'no_speaker';
  mic: TalkDevice | null;
  speaker: TalkDevice | null;
  auto: { mic: string | null; speaker: string | null };
  mics: TalkDevice[];
  speakers: TalkDevice[];
  chosen: { mic: string | null; speaker: string | null };
  since: number | null;
  by: string | null;
};

/** What the receiver of voice says every second. */
export type Heard = { seq: number; lost: number; via: 'direct' | 'relay' };

export type FromPc =
  | { t: 'state'; phase: Phase; room: Room; weak: boolean; since: number | null }
  | { t: 'volume'; value: number; muted: boolean }
  | ({ t: 'heard' } & Heard)
  | ({ t: 'rtc' } & Signal)
  | { t: 'error'; code: string; msg: string }
  | { t: 'closed'; reason: Reason };

/** `t` stands first in every message. */
export type ToPc =
  | ({ t: 'heard' } & Heard)
  | { t: 'volume'; value: number }
  | { t: 'here' } | { t: 'pause' } | { t: 'resume' } | { t: 'end' }
  | ({ t: 'rtc' } & Signal);
