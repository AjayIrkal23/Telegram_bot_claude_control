import type { RtcFields } from '../types/wire.ts';

/** The direct path between the two devices (contracts 14.3): we offer, the PC answers. The only file that knows WebRTC. */
export type DirectEvents = {
  signal(fields: RtcFields): void;
  opened(): void;
  message(text: string): void;
  part(buffer: ArrayBuffer): void;
  /** It did not come about, or it is over. Once. */
  gone(): void;
};

export type Direct = {
  readonly ready: boolean;
  /** Bytes that still wait here. */
  readonly waiting: number;
  hear(fields: RtcFields): void;
  send(text: string): void;
  /** Without order and without a second try: for positions. */
  toss(text: string): void;
  close(): void;
};

const IN_TIME_MS = 4000;
const STUN = 'stun:stun.cloudflare.com:3478';

export const canGoDirect = (): boolean => typeof RTCPeerConnection === 'function';

export function openDirect(on: DirectEvents): Direct {
  const peer = new RTCPeerConnection({ iceServers: [{ urls: STUN }] });
  const video = peer.createDataChannel('video');
  const ctl = peer.createDataChannel('ctl');
  const move = peer.createDataChannel('move', { ordered: false, maxRetransmits: 0 });
  video.binaryType = 'arraybuffer';
  let over = false;
  let ready = false;
  // Both sides may name addresses before the other knows what they belong to.
  let ours: RtcFields[] | null = [];
  let theirs: RTCIceCandidateInit[] | null = [];

  const end = () => {
    if (over) return;
    over = true;
    ready = false;
    clearTimeout(timer);
    peer.close();
    on.gone();
  };
  const timer = window.setTimeout(end, IN_TIME_MS);
  const opened = () => {
    if (over || ready || video.readyState !== 'open' || ctl.readyState !== 'open') return;
    ready = true;
    clearTimeout(timer);
    on.opened();
  };

  for (const channel of [video, ctl]) {
    channel.onopen = opened;
    channel.onclose = end;
    channel.onerror = end;
  }
  video.onmessage = ({ data }) => { if (!over && data instanceof ArrayBuffer) on.part(data); };
  ctl.onmessage = ({ data }) => { if (!over && typeof data === 'string') on.message(data); };
  // `disconnected` comes after seconds without an answer: the picture has stood still for that long already.
  peer.onconnectionstatechange = () => { if (['disconnected', 'failed', 'closed'].includes(peer.connectionState)) end(); };
  peer.onicecandidate = ({ candidate }) => {
    if (!candidate?.candidate || over) return;
    const fields = { mline: candidate.sdpMLineIndex ?? 0, candidate: candidate.candidate };
    if (ours) ours.push(fields); else on.signal(fields);
  };

  const offer = async () => {
    await peer.setLocalDescription();
    if (over) return;
    on.signal({ type: 'offer', sdp: peer.localDescription!.sdp });
    ours?.forEach(on.signal);
    ours = null;
  };
  const answer = async (sdp: string) => {
    await peer.setRemoteDescription({ type: 'answer', sdp });
    const waiting = theirs ?? [];
    theirs = null;
    waiting.forEach(add);
  };
  const add = (candidate: RTCIceCandidateInit) => { peer.addIceCandidate(candidate).catch(() => {}); };     // one bad address is no loss
  offer().catch(end);

  return {
    get ready() { return ready; },
    get waiting() { return ctl.bufferedAmount + move.bufferedAmount; },
    hear: ({ type, sdp, mline, candidate }) => {
      if (over) return;
      if (type === 'answer' && sdp) answer(sdp).catch(end);
      else if (candidate) {
        const found = { candidate, sdpMLineIndex: mline ?? 0 };
        if (theirs) theirs.push(found); else add(found);
      }
    },
    send: (text) => ctl.send(text),
    toss: (text) => (move.readyState === 'open' ? move : ctl).send(text),
    close: () => { on = { ...on, gone: () => {} }; end(); },
  };
}
