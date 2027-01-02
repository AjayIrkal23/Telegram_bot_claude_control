import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { canPeer, openPeer, type PeerEvents } from './peer.ts';

/** A connection with one channel, and the order in which it is used. */
class Channel {
  readyState = 'connecting';
  onopen?: () => void; onclose?: () => void; onerror?: () => void;
  open() { this.readyState = 'open'; this.onopen?.(); }
}
class Connection {
  static last: Connection;
  order: string[] = [];
  channels: Channel[] = [];
  connectionState = 'new'; localDescription = { sdp: 'offer' };
  candidates: object[] = [];
  onicecandidate?: (event: object) => void; onconnectionstatechange?: () => void;
  constructor() { Connection.last = this; }
  createDataChannel() { this.order.push('channel'); const one = new Channel(); this.channels.push(one); return one; }
  async setLocalDescription() { this.order.push('offer'); this.onicecandidate?.({ candidate: { candidate: 'early', sdpMLineIndex: null } }); }
  async setRemoteDescription() { this.order.push('answer'); }
  async addIceCandidate(candidate: object) { this.candidates.push(candidate); }
  close() { this.order.push('closed'); }
}

let told: unknown[];
let on: PeerEvents;
const open = () => openPeer(on, (connection) => [connection.createDataChannel('voice')]);
const settle = () => vi.advanceTimersByTimeAsync(0);
beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('RTCPeerConnection', Connection);
  told = [];
  on = { signal: (fields) => told.push(fields), opened: () => told.push('opened'), gone: () => told.push('gone') };
});
afterEach(() => vi.unstubAllGlobals());

test('the channels are made before the offer, and the addresses follow it', async () => {
  open();
  expect(Connection.last.order).toEqual(['channel', 'offer']);
  await settle();
  expect(told).toEqual([{ type: 'offer', sdp: 'offer' }, { mline: 0, candidate: 'early' }]);
});

test('it is there when the channel is open, and not after its end', async () => {
  const peer = open();
  expect(peer.ready).toBe(false);
  Connection.last.channels[0].open();
  expect(peer.ready).toBe(true);
  vi.advanceTimersByTime(10_000);
  Connection.last.channels[0].onclose!();
  Connection.last.channels[0].onerror!();
  expect(told.filter((one) => one === 'gone')).toHaveLength(1);
  expect([peer.ready, peer.over]).toEqual([false, true]);
});

test('4 seconds without an open channel end it', () => {
  const peer = open();
  vi.advanceTimersByTime(4000);
  expect(told).toContain('gone');
  expect(Connection.last.order).toContain('closed');
  expect(peer.over).toBe(true);
});

test('a connection that fails is over, and closing it ourselves is no loss', () => {
  const peer = open();
  Connection.last.connectionState = 'failed';
  Connection.last.onconnectionstatechange!();
  expect(told).toEqual(['gone']);
  told = [];
  open().close();
  expect(told).toEqual([]);
  peer.close();
});

test('addresses of the other side wait for its answer', async () => {
  const peer = open();
  await settle();
  peer.hear({ mline: 1, candidate: 'one' });
  expect(Connection.last.candidates).toEqual([]);
  peer.hear({ type: 'answer', sdp: 'yes' });
  await settle();
  peer.hear({ candidate: 'two' });
  expect(Connection.last.candidates).toEqual([{ candidate: 'one', sdpMLineIndex: 1 }, { candidate: 'two', sdpMLineIndex: 0 }]);
});

test('a browser without WebRTC', () => {
  expect(canPeer()).toBe(true);
  vi.stubGlobal('RTCPeerConnection', undefined);
  expect(canPeer()).toBe(false);
});
