import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { asCall } from './asCall.ts';

/** Two connections of one page: an offer, an answer, and the track comes out of the second. */
class Connection {
  static made: Connection[] = [];
  connectionState = 'new';
  localDescription: object | null = null;
  tracks: unknown[] = [];
  steps: string[] = [];
  closed = false;
  ontrack?: (event: object) => void; onicecandidate?: (event: object) => void; onconnectionstatechange?: () => void;
  constructor() { Connection.made.push(this); }
  addTrack(track: unknown) { this.tracks.push(track); }
  async addIceCandidate() {}
  async setLocalDescription() { this.localDescription = { of: Connection.made.indexOf(this) }; this.steps.push('local'); }
  async setRemoteDescription() { this.steps.push('remote'); this.ontrack?.({ streams: ['far'] }); }
  close() { this.closed = true; }
}

const stream = { getTracks: () => ['voice'] } as unknown as MediaStream;
let play: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  vi.useFakeTimers();
  Connection.made = [];
  vi.stubGlobal('RTCPeerConnection', Connection);
  play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(async () => {});
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {});
});
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

test('the stream goes through two connections into an audio element', async () => {
  const directly = vi.fn();
  const call = asCall(stream, directly);
  await vi.advanceTimersByTimeAsync(0);
  const [from, to] = Connection.made;
  expect([from.tracks, from.steps, to.steps]).toEqual([['voice'], ['local', 'remote'], ['remote', 'local']]);
  expect(play).toHaveBeenCalledTimes(1);
  to.connectionState = 'connected';
  to.onconnectionstatechange!();
  vi.advanceTimersByTime(5000);
  expect(directly).not.toHaveBeenCalled();
  call.close();
  expect([from.closed, to.closed]).toEqual([true, true]);
});

test('not connected after 2 s it is played directly', () => {
  const directly = vi.fn();
  asCall(stream, directly);
  vi.advanceTimersByTime(1900);
  expect(directly).not.toHaveBeenCalled();
  vi.advanceTimersByTime(100);
  expect(directly).toHaveBeenCalledTimes(1);
  expect(Connection.made.every(({ closed }) => closed)).toBe(true);
});

test('a phone that will not play it, or knows no connections, plays directly', async () => {
  play.mockImplementation(async () => { throw new Error('not allowed'); });
  const directly = vi.fn();
  asCall(stream, directly);
  await vi.advanceTimersByTimeAsync(0);
  expect(directly).toHaveBeenCalledTimes(1);
  vi.stubGlobal('RTCPeerConnection', undefined);
  asCall(stream, directly).close();
  expect(directly).toHaveBeenCalledTimes(2);
});
