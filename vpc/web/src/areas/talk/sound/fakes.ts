import { vi } from 'vitest';

/** What jsdom lacks of a browser's sound, for the tests of this area. `order` notes what was asked first, because that counts in a tap. */
export class FakeTrack {
  readyState = 'live';
  muted = false;
  enabled = true;
  #heard: Record<string, (() => void)[]> = {};
  addEventListener(name: string, heard: () => void): void { (this.#heard[name] ??= []).push(heard); }
  stop(): void { this.readyState = 'ended'; }
  #tell(name: string): void { this.#heard[name]?.forEach((heard) => heard()); }
  // --- what the system does
  end(): void { this.readyState = 'ended'; this.#tell('ended'); }
  silence(on: boolean): void { this.muted = on; this.#tell(on ? 'mute' : 'unmute'); }
}

export class FakeStream {
  track = new FakeTrack();
  getTracks(): FakeTrack[] { return [this.track]; }
  getAudioTracks(): FakeTrack[] { return [this.track]; }
}

export type Sound = ReturnType<typeof fakeSound>;

export function fakeSound() {
  const sound = {
    order: [] as string[],
    wanted: [] as object[],
    streams: [] as FakeStream[],
    /** The name of the error with which the next requests for the microphone end. */
    deny: '',
    supported: true,
    contexts: [] as { state: string }[],
    nodes: [] as { say(samples: Float32Array): void }[],
    configured: [] as { bitrate: number }[],
    played: [] as number[],
    beeps: [] as number[],
    modules: [] as string[],
    locks: [] as { released: boolean }[],
    /** One packet of the microphone, as the worklet hands it over. */
    speak: () => sound.nodes.at(-1)!.say(new Float32Array(960)),
  };
  vi.stubGlobal('AudioContext', class {
    state = 'suspended';
    currentTime = 0;
    destination = {};
    audioWorklet = { addModule: async (url: string) => { sound.modules.push(url); } };
    constructor() { sound.contexts.push(this); sound.order.push('AudioContext'); }
    resume() { sound.order.push('resume'); this.state = 'running'; return Promise.resolve(); }
    close() { this.state = 'closed'; return Promise.resolve(); }
    createMediaStreamSource = () => ({ connect() {}, disconnect() {} });
    createMediaStreamDestination = () => { sound.order.push('call'); return { stream: {} }; };
    createOscillator = () => ({ frequency: { value: 0 }, connect: (to: unknown) => to, start: (at: number) => sound.beeps.push(at), stop() {} });
    createGain = () => ({ gain: { value: 1 }, connect: (to: unknown) => to });
    createBuffer = (_channels: number, frames: number, rate: number) => ({ duration: frames / rate, getChannelData: () => new Float32Array(frames) });
    createBufferSource = () => ({ connect() {}, start: (at: number) => sound.played.push(at), buffer: null });
  });
  vi.stubGlobal('AudioWorkletNode', class {
    port = { onmessage: null as null | ((event: { data: Float32Array }) => void), close() {} };
    constructor() { sound.nodes.push(this); }
    connect() {}
    disconnect() {}
    say(samples: Float32Array) { this.port.onmessage?.({ data: samples }); }
  });
  vi.stubGlobal('AudioData', class { close() {} });
  vi.stubGlobal('AudioEncoder', class {
    static isConfigSupported = async () => ({ supported: sound.supported });
    state = 'unconfigured';
    output: (chunk: object) => void;
    constructor({ output }: { output: (chunk: object) => void }) { this.output = output; }
    configure(config: { bitrate: number }) { sound.configured.push(config); this.state = 'configured'; }
    encode() { this.output({ byteLength: 60, copyTo() {} }); }
    close() { this.state = 'closed'; }
  });
  vi.stubGlobal('AudioDecoder', class {
    state = 'configured';
    output: (data: object) => void;
    constructor({ output }: { output: (data: object) => void }) { this.output = output; }
    configure() {}
    decode() { this.output({ numberOfChannels: 1, numberOfFrames: 960, sampleRate: 48_000, copyTo() {}, close() {} }); }
    close() { this.state = 'closed'; }
  });
  vi.stubGlobal('EncodedAudioChunk', class {});
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: {
      getUserMedia: (wanted: object) => {
        sound.order.push('getUserMedia');
        sound.wanted.push(wanted);
        if (sound.deny) return Promise.reject(Object.assign(new Error(sound.deny), { name: sound.deny }));
        const stream = new FakeStream();
        sound.streams.push(stream);
        return Promise.resolve(stream);
      },
    },
  });
  Object.defineProperty(navigator, 'wakeLock', {
    configurable: true,
    value: {
      request: async () => {
        const lock = { released: false, release: async () => { lock.released = true; } };
        sound.locks.push(lock);
        return lock;
      },
    },
  });
  return sound;
}

/** jsdom again as it is. */
export function noSound(): void {
  vi.unstubAllGlobals();
  delete (navigator as { mediaDevices?: unknown }).mediaDevices;
  delete (navigator as { wakeLock?: unknown }).wakeLock;
}
