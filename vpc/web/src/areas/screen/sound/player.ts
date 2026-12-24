/** Plays what the PC plays: Opus packets of 20 ms, 48 kHz stereo. The only file that knows `AudioDecoder` and `AudioContext`. */
const RATE = 48_000;
const AHEAD_S = 0.06;                 // so much waits to be played: enough for an uneven line
const TOO_MUCH_S = 0.3;               // more has piled up: leave some out, or the sound runs behind the picture

export const canListen = (): boolean => typeof AudioDecoder === 'function' && typeof AudioContext === 'function';

export type Player = { put(data: Uint8Array<ArrayBuffer>): void; close(): void };

/** Inside a tap, because a browser allows sound only then. */
export function openPlayer(failed: () => void): Player {
  const context = new AudioContext({ sampleRate: RATE, latencyHint: 'interactive' });
  void context.resume();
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
    if (next - now > TOO_MUCH_S) { sound.close(); return; }
    const buffer = context.createBuffer(numberOfChannels, numberOfFrames, sampleRate);
    for (let channel = 0; channel < numberOfChannels; channel += 1) {
      sound.copyTo(buffer.getChannelData(channel), { planeIndex: channel, format: 'f32-planar' });
    }
    sound.close();
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(context.destination);
    if (next < now) next = now + AHEAD_S;             // the first one, or after a silence
    source.start(next);
    next += buffer.duration;
  };
  const decoder = new AudioDecoder({
    output: (sound) => { if (over) sound.close(); else play(sound); },
    error: () => { if (!over) { close(); failed(); } },
  });
  decoder.configure({ codec: 'opus', sampleRate: RATE, numberOfChannels: 2 });
  return {
    put: (data) => {
      if (over || !data.byteLength) return;
      count += 1;
      decoder.decode(new EncodedAudioChunk({ type: 'key', timestamp: count * 20_000, data }));
    },
    close,
  };
}
