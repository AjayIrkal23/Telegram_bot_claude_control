import type { FromPc } from '../types.ts';

/** Stand-ins for the two lines, for the tests of this area. `FakeSocket.made` holds every socket that was opened. */
export class FakeSocket {
  static made: FakeSocket[] = [];
  readyState = 0;
  bufferedAmount = 0;
  binaryType = '';
  url: string;
  sent: any[] = [];
  #heard: Record<string, ((event: any) => void)[]> = {};
  constructor(url = '') { this.url = url; FakeSocket.made.push(this); }
  addEventListener(name: string, heard: (event: any) => void): void { (this.#heard[name] ??= []).push(heard); }
  #tell(name: string, event: object = {}): void { this.#heard[name]?.forEach((heard) => heard(event)); }
  send(data: string | Uint8Array): void { this.sent.push(typeof data === 'string' ? JSON.parse(data) : data); }
  close(): void { this.end(1000); }

  // --- the PC's side
  open(): void { this.readyState = 1; this.#tell('open'); }
  say(message: FromPc): void { this.#tell('message', { data: JSON.stringify(message) }); }
  voice(message: Uint8Array<ArrayBuffer>): void { this.#tell('message', { data: message.buffer }); }
  end(code: number): void { if (this.readyState < 3) { this.readyState = 3; this.#tell('close', { code }); } }

  /** What the app said, without `heard`, which goes by itself. */
  get said(): any[] { return this.sent.filter((one) => one.t && one.t !== 'heard'); }
  get packets(): Uint8Array<ArrayBuffer>[] { return this.sent.filter((one): one is Uint8Array<ArrayBuffer> => one instanceof Uint8Array); }
}

export class FakeChannel {
  readyState = 'connecting';
  bufferedAmount = 0;
  binaryType = '';
  sent: Uint8Array[] = [];
  onopen?: () => void; onclose?: () => void; onerror?: () => void; onmessage?: (event: { data: unknown }) => void;
  label: string;
  options?: object;
  constructor(label: string, options?: object) { [this.label, this.options] = [label, options]; }
  send(data: Uint8Array): void { this.sent.push(data); }
  open(): void { this.readyState = 'open'; this.onopen?.(); }
}

/** `RTCPeerConnection` as far as the direct line uses it. */
export class FakeConnection {
  static made: FakeConnection[] = [];
  channels: FakeChannel[] = [];
  connectionState = 'new';
  localDescription = { sdp: 'offer' };
  remote: object | null = null;
  closed = false;
  constructor() { FakeConnection.made.push(this); }
  createDataChannel(label: string, options?: object): FakeChannel { const one = new FakeChannel(label, options); this.channels.push(one); return one; }
  async setLocalDescription(): Promise<void> {}
  async setRemoteDescription(description: object): Promise<void> { this.remote = description; }
  async addIceCandidate(): Promise<void> {}
  close(): void { this.closed = true; }
}
