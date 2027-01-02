/** Plays Opus packets of 20 ms at 48 kHz: the sound of the PC, and the voice of a conversation. The only file that knows `AudioDecoder`. */
const RATE = 48_000;
const AHEAD_S = 0.06;                 // so much waits to be played: enough for an uneven line
const TOO_MUCH_S = 0.3;               // more has piled up: leave some out, or the sound runs behind the picture
const MORE_S = 0.04;                  // of `ahead`: so much more after a gap,
const LESS_S = 0.02;                  // so much less after CALM_S without one,
const CALM_S = 10;
const SPARE_S = 0.2;                  // and so much more than the target may wait before a packet is left out

export const canListen = (): boolean => typeof AudioDecoder === 'function' && typeof AudioContext === 'function';

export type Player = { put(data: Uint8Array<ArrayBuffer>): void; close(): void };
export type PlayerOptions = {
  channels?: 1 | 2;
  /** In seconds: holds `from` ahead, more after each gap up to `to`. Without it, always the same little. */
  ahead?: { from: number; to: number };
  /** Takes the sound as a stream instead of the loudspeaker, and can ask for the loudspeaker after all. */
  into?: (stream: MediaStream, directly: () => void) => void;
};

/** Inside a tap, because a browser allows sound only then. */
export function openPlayer(failed: () => void, { channels = 2, ahead, into }: PlayerOptions = {}): Player {
  const context = new AudioContext({ sampleRate: RATE, latencyHint: 'interactive' });
  void context.resume();
  let out: AudioNode = context.destination;
  if (into) {
    const call = context.createMediaStreamDestination();
    out = call;
    into(call.stream, () => { out = context.destination; });
  }
  let target = ahead?.from ?? AHEAD_S;
  let calm = 0;                                     // since when there was no gap
  let next = 0;
  let count = 0;
  let over = false;
  const close = () => {
    if (over) return;
    over = true;
    if (decoder.state !== 'closed') decoder.close();
    void context.close();
  };
  const play = (sound: AudioData) => {
    const { numberOfChannels, numberOfFrames, sampleRate } = sound;
    const now = context.currentTime;
    if (ahead && now - calm >= CALM_S) { target = Math.max(ahead.from, target - LESS_S); calm = now; }
    if (next - now > (ahead ? target + SPARE_S : TOO_MUCH_S)) { sound.close(); return; }
    const buffer = context.createBuffer(numberOfChannels, numberOfFrames, sampleRate);
    for (let channel = 0; channel < numberOfChannels; channel += 1) {
      sound.copyTo(buffer.getChannelData(channel), { planeIndex: channel, format: 'f32-planar' });
    }
    sound.close();
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(out);
    if (next < now) {                                 // the first one, or after a silence
      if (ahead && next) { target = Math.min(ahead.to, target + MORE_S); calm = now; }
      next = now + target;
    }
    source.start(next);
    next += buffer.duration;
  };
  const decoder = new AudioDecoder({
    output: (sound) => { if (over) sound.close(); else play(sound); },
    error: () => { if (!over) { close(); failed(); } },
  });
  decoder.configure({ codec: 'opus', sampleRate: RATE, numberOfChannels: channels });
  return {
    put: (data) => {
      if (over || !data.byteLength) return;
      if (context.state !== 'running') void context.resume().catch(() => {});       // the system takes the sound away, e.g. for a call
      count += 1;
      decoder.decode(new EncodedAudioChunk({ type: 'key', timestamp: count * 20_000, data }));
    },
    close,
  };
}
