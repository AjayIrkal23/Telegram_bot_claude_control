import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { canGoDirect, openDirect, type DirectEvents } from './direct.ts';

/** The rules of contracts 14.3 with a stand-in for `RTCPeerConnection`. */
class Channel {
  readyState = 'connecting'; bufferedAmount = 0; binaryType = '';
  onopen?: () => void; onclose?: () => void; onerror?: () => void; onmessage?: (event: { data: unknown }) => void;
  sent: string[] = [];
  label: string; options?: object;
  constructor(label: string, options?: object) { this.label = label; this.options = options; }
  send(text: string) { this.sent.push(text); }
  open() { this.readyState = 'open'; this.onopen?.(); }
}
class Peer {
  static last: Peer;
  channels: Record<string, Channel> = {};
  connectionState = 'new'; localDescription = { sdp: 'offer' }; closed = false;
  remote: object | null = null; candidates: object[] = [];
  onicecandidate?: (event: object) => void; onconnectionstatechange?: () => void;
  config: any;
  constructor(config: object) { Peer.last = this; this.config = config; }
  createDataChannel(label: string, options?: object) { return this.channels[label] = new Channel(label, options); }
  async setLocalDescription() { this.onicecandidate?.({ candidate: { candidate: 'early', sdpMLineIndex: 0 } }); }
  async setRemoteDescription(description: object) { this.remote = description; }
  async addIceCandidate(candidate: object) { this.candidates.push(candidate); }
  close() { this.closed = true; }
}

let said: any[];
let events: DirectEvents;
let gone: number;
let opened: number;
beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('RTCPeerConnection', Peer);
  [said, gone, opened] = [[], 0, 0];
  events = { signal: (fields) => said.push(fields), opened: () => { opened += 1; }, message: (text) => said.push(text), part: (buffer) => said.push(buffer.byteLength), gone: () => { gone += 1; } };
});
afterEach(() => vi.unstubAllGlobals());
const settle = () => vi.advanceTimersByTimeAsync(0);

test('three channels as the contract names them, and the offer before the addresses', async () => {
  openDirect(events);
  const { channels, config } = Peer.last;
  expect(config.iceServers).toEqual([{ urls: 'stun:stun.cloudflare.com:3478' }]);
  expect(Object.keys(channels)).toEqual(['video', 'ctl', 'move']);
  expect(channels.video.options).toBeUndefined();                           // in order, reliable
  expect(channels.move.options).toEqual({ ordered: false, maxRetransmits: 0 });
  await settle();
  expect(said).toEqual([{ type: 'offer', sdp: 'offer' }, { mline: 0, candidate: 'early' }]);
});

test('addresses of the PC wait for its answer', async () => {
  const direct = openDirect(events);
  await settle();
  direct.hear({ mline: 0, candidate: 'one' });
  expect(Peer.last.candidates).toEqual([]);
  direct.hear({ type: 'answer', sdp: 'yes' });
  await settle();
  direct.hear({ mline: 0, candidate: 'two' });
  expect(Peer.last.remote).toEqual({ type: 'answer', sdp: 'yes' });
  expect(Peer.last.candidates).toEqual([{ candidate: 'one', sdpMLineIndex: 0 }, { candidate: 'two', sdpMLineIndex: 0 }]);
});

test('without an open path after 4 seconds the socket goes on alone', () => {
  openDirect(events);
  Peer.last.channels.video.open();
  vi.advanceTimersByTime(3900);
  expect(gone).toBe(0);
  vi.advanceTimersByTime(200);
  expect(gone).toBe(1);
  expect(Peer.last.closed).toBe(true);
  Peer.last.channels.ctl.open();
  expect(opened).toBe(0);
});

test('it is there when pictures and messages have their channel, and its end is told once', () => {
  const direct = openDirect(events);
  const { channels } = Peer.last;
  channels.video.open();
  expect(direct.ready).toBe(false);
  channels.ctl.open();
  expect(direct.ready).toBe(true);
  vi.advanceTimersByTime(10_000);
  expect(gone).toBe(0);
  direct.toss('a');                                                         // `move` is not open yet
  channels.move.open();
  direct.toss('b');
  expect([channels.ctl.sent, channels.move.sent]).toEqual([['a'], ['b']]);
  channels.video.onmessage!({ data: new ArrayBuffer(9) });
  channels.ctl.onmessage!({ data: '{"t":"x"}' });
  expect(said.slice(-2)).toEqual([9, '{"t":"x"}']);
  Peer.last.connectionState = 'disconnected';
  Peer.last.onconnectionstatechange!();
  channels.ctl.onclose!();
  expect(gone).toBe(1);
  expect(direct.ready).toBe(false);
});

test('closing it ourselves is no loss', () => {
  openDirect(events).close();
  expect(Peer.last.closed).toBe(true);
  vi.advanceTimersByTime(10_000);
  expect(gone).toBe(0);
});

test('a browser without WebRTC', () => {
  expect(canGoDirect()).toBe(true);
  vi.stubGlobal('RTCPeerConnection', undefined);
  expect(canGoDirect()).toBe(false);
});
