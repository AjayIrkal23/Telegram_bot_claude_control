/** The direct path between the two devices (contracts 14.3): we offer, the other side answers, and it has 4 s to come about. The live screen and a conversation each put their own channels on it. */

export type Signal = { type?: 'offer' | 'answer'; sdp?: string; mline?: number | null; candidate?: string };

export type PeerEvents = {
  signal(fields: Signal): void;
  opened(): void;
  /** It did not come about, or it is over. Once. */
  gone(): void;
};

export type Peer = {
  readonly ready: boolean;
  /** Nothing that still arrives counts. */
  readonly over: boolean;
  hear(fields: Signal): void;
  /** Closing it ourselves is no loss. */
  close(): void;
};

const IN_TIME_MS = 4000;
const STUN = 'stun:stun.cloudflare.com:3478';

export const canPeer = (): boolean => typeof RTCPeerConnection === 'function';

/** `channels` makes them before the offer and returns those that have to be open: their end is the end of the path. */
export function openPeer(on: PeerEvents, channels: (connection: RTCPeerConnection) => RTCDataChannel[]): Peer {
  const connection = new RTCPeerConnection({ iceServers: [{ urls: STUN }] });
  const needed = channels(connection);
  let over = false;
  let ready = false;
  // Both sides may name addresses before the other knows what they belong to.
  let ours: Signal[] | null = [];
  let theirs: RTCIceCandidateInit[] | null = [];

  const end = () => {
    if (over) return;
    over = true;
    ready = false;
    clearTimeout(timer);
    connection.close();
    on.gone();
  };
  const timer = window.setTimeout(end, IN_TIME_MS);
  const opened = () => {
    if (over || ready || needed.some(({ readyState }) => readyState !== 'open')) return;
    ready = true;
    clearTimeout(timer);
    on.opened();
  };

  for (const channel of needed) {
    channel.onopen = opened;
    channel.onclose = end;
    channel.onerror = end;
  }
  // `disconnected` comes after seconds without an answer: whatever is shown or played has stood still for that long already.
  connection.onconnectionstatechange = () => { if (['disconnected', 'failed', 'closed'].includes(connection.connectionState)) end(); };
  connection.onicecandidate = ({ candidate }) => {
    if (!candidate?.candidate || over) return;
    const fields = { mline: candidate.sdpMLineIndex ?? 0, candidate: candidate.candidate };
    if (ours) ours.push(fields); else on.signal(fields);
  };

  const offer = async () => {
    await connection.setLocalDescription();
    if (over) return;
    on.signal({ type: 'offer', sdp: connection.localDescription!.sdp });
    ours?.forEach(on.signal);
    ours = null;
  };
  const answer = async (sdp: string) => {
    await connection.setRemoteDescription({ type: 'answer', sdp });
    const waiting = theirs ?? [];
    theirs = null;
    waiting.forEach(add);
  };
  const add = (candidate: RTCIceCandidateInit) => { connection.addIceCandidate(candidate).catch(() => {}); };     // one bad address is no loss
  offer().catch(end);

  return {
    get ready() { return ready; },
    get over() { return over; },
    hear: ({ type, sdp, mline, candidate }) => {
      if (over) return;
      if (type === 'answer' && sdp) answer(sdp).catch(end);
      else if (candidate) {
        const found = { candidate, sdpMLineIndex: mline ?? 0 };
        if (theirs) theirs.push(found); else add(found);
      }
    },
    close: () => { on = { ...on, gone: () => {} }; end(); },
  };
}
