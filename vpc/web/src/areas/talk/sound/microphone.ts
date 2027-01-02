import { VpcError } from '../../../core/net/error.ts';
import { isVisible } from '../../../core/state/visible.ts';
import { canListen } from '../../screen/sound/player.ts';
import worklet from './collect.worklet.js?url';

export type MicrophoneEvents = {
  packet(packet: Uint8Array<ArrayBuffer>): void;
  /** The system took it away, and asking once more gave nothing. */
  lost(): void;
  /** The encoder broke. */
  failed(): void;
};

export type Refusal = 'refused' | 'no_microphone' | 'old_browser' | VpcError;

export type Microphone = {
  /** Resolves when packets come, else rejects with why they never will (`Refusal`). */
  ready: Promise<void>;
  /** Packets of silence go on, and the permission stays. */
  mute(on: boolean): void;
  rate(kbit: number): void;
  /** Before `resume`: asks once more when the system has taken it away. False when it is gone, which `lost` has told. */
  heal(): Promise<boolean>;
  resume(): void;
  beep(): void;
  close(): void;
};

const RATE = 48_000;
const PACKET_US = 20_000;
const MUTED_MS = 2000;
const AGAIN_MS = 5000;           // taken away again so soon is gone: else Telegram would ask him over and over
const WANTED = { audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } };

export const canTalk = (): boolean =>
  typeof AudioEncoder === 'function' && typeof AudioWorkletNode === 'function' && canListen() && Boolean(navigator.mediaDevices?.getUserMedia);

const config = (kbit: number): AudioEncoderConfig => ({ codec: 'opus', sampleRate: RATE, numberOfChannels: 1, bitrate: kbit * 1000, opus: { frameDuration: PACKET_US } });
const stop = (stream: MediaStream | null) => stream?.getTracks().forEach((track) => track.stop());

function refusal({ name }: Error): Refusal {
  if (name === 'NotAllowedError' || name === 'SecurityError') return 'refused';
  if (name === 'NotFoundError' || name === 'OverconstrainedError') return 'no_microphone';
  return new VpcError('failed', 'The microphone of this device could not be opened.');
}

/** Inside a tap: the permission is asked and the sound begins there, before anything is waited for. */
export function openMicrophone(on: MicrophoneEvents): Microphone {
  const asked = navigator.mediaDevices.getUserMedia(WANTED);
  let stream: MediaStream | null = null;
  let closed = false;
  // a microphone that opens after the end is closed at once
  asked.then((late) => { if (closed) stop(late); }, () => {});
  let context: AudioContext;
  try {
    context = new AudioContext({ sampleRate: RATE, latencyHint: 'interactive' });
    void context.resume();
  } catch (error) {
    closed = true;
    throw error;
  }
  let node: AudioWorkletNode | null = null;
  let source: MediaStreamAudioSourceNode | null = null;
  let encoder: AudioEncoder | null = null;
  let muted = false;
  let kbit = 24;
  let count = 0;
  let waiting = 0;                       // the 2 s of a muted track
  let renewedAt = -Infinity;
  let renewing: Promise<boolean> | null = null;

  const track = () => stream?.getAudioTracks()[0];
  const taken = () => { const one = track(); return !one || one.readyState === 'ended' || one.muted; };
  const gone = () => { if (!closed) on.lost(); return false; };
  const wait = () => {
    clearTimeout(waiting);
    waiting = window.setTimeout(() => { if (isVisible()) void renew(); }, MUTED_MS);
  };

  const attach = (next: MediaStream) => {
    clearTimeout(waiting);
    source?.disconnect();
    if (next !== stream) stop(stream);
    stream = next;
    const one = track();
    if (!one) return;
    one.enabled = !muted;
    source = context.createMediaStreamSource(next);
    source.connect(node!);
    one.addEventListener('ended', () => { if (isVisible()) void renew(); });
    one.addEventListener('mute', wait);
    one.addEventListener('unmute', () => clearTimeout(waiting));
    if (one.muted) wait();
  };

  const renew = (): Promise<boolean> => renewing ??= (async () => {
    clearTimeout(waiting);
    if (closed || !taken()) return !closed;
    if (Date.now() - renewedAt < AGAIN_MS) return gone();
    let next: MediaStream;
    try { next = await navigator.mediaDevices.getUserMedia(WANTED); } catch { return gone(); }
    if (closed) { stop(next); return false; }
    renewedAt = Date.now();                    // not when asked: Telegram's question may stand for long
    attach(next);
    return track() && track()!.readyState !== 'ended' ? true : gone();
  })().finally(() => { renewing = null; });

  const encode = (samples: Float32Array<ArrayBuffer>) => {
    if (encoder?.state !== 'configured') return;
    const data = new AudioData({ format: 'f32-planar', sampleRate: RATE, numberOfFrames: samples.length, numberOfChannels: 1, timestamp: count++ * PACKET_US, data: samples });
    encoder.encode(data);
    data.close();
  };

  const supported = AudioEncoder.isConfigSupported(config(kbit)).then((said) => said.supported === true, () => false);
  const loaded = context.audioWorklet.addModule(worklet);
  loaded.catch(() => {});
  const ready = (async () => {
    const first = await asked.catch((error: Error) => { throw refusal(error); });
    if (closed) return;
    stream = first;                              // from here on `close` stops it
    try {
      if (!await supported) throw 'old_browser';
      await loaded;
      if (closed) return;
      encoder = new AudioEncoder({
        output: (chunk) => {
          const packet = new Uint8Array(chunk.byteLength);
          chunk.copyTo(packet);
          if (!closed && packet.length > 0 && packet.length <= 400) on.packet(packet);       // what the wire carries (SPEC talk 5.2)
        },
        error: () => { if (!closed) on.failed(); },
      });
      encoder.configure(config(kbit));
      node = new AudioWorkletNode(context, 'collect', { channelCount: 1, channelCountMode: 'explicit' });
      node.port.onmessage = ({ data }) => encode(data);
      node.connect(context.destination);         // it says nothing there, and some browsers run only what leads somewhere
      attach(first);
    } catch (error) {
      stop(first);
      throw error === 'old_browser' ? error : new VpcError('failed', 'This device cannot send your voice.');
    }
  })();
  ready.catch(() => {});

  return {
    ready,
    mute: (next) => { muted = next; const one = track(); if (one) one.enabled = !next; },
    rate: (next) => {
      if (next === kbit) return;
      kbit = next;
      if (encoder?.state === 'configured') encoder.configure(config(kbit));
    },
    heal: async () => {
      const one = track();
      if (one && one.readyState !== 'ended' && one.muted) await new Promise((done) => { setTimeout(done, MUTED_MS); });
      renewedAt = -Infinity;                     // his return is a new occasion, however soon
      return renew();
    },
    resume: () => { if (!closed && context.state !== 'running') void context.resume().catch(() => {}); },
    beep: () => {
      for (const at of [0, 0.3]) {
        const tone = context.createOscillator();
        const level = context.createGain();
        level.gain.value = 0.2;
        tone.frequency.value = 880;
        tone.connect(level).connect(context.destination);
        tone.start(context.currentTime + at);
        tone.stop(context.currentTime + at + 0.15);
      }
    },
    close: () => {
      if (closed) return;
      closed = true;
      clearTimeout(waiting);
      source?.disconnect();
      stop(stream);
      node?.port.close();
      node?.disconnect();
      if (encoder && encoder.state !== 'closed') encoder.close();
      void context.close();
    },
  };
}
