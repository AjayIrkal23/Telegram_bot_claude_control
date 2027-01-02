import { canPeer } from '../../../core/net/peer.ts';

const IN_TIME_MS = 2000;

/**
 * For Android (SPEC talk 5.7): the echo canceller of a phone hears what is played as a call, and only that. So the voice goes through two
 * connections of this page into an `<audio>` element. `directly` is asked for when they are not there after 2 s.
 */
export function asCall(stream: MediaStream, directly: () => void): { close(): void } {
  if (!canPeer()) {
    directly();
    return { close: () => {} };
  }
  const audio = new Audio();
  audio.autoplay = true;
  const from = new RTCPeerConnection();
  const to = new RTCPeerConnection();
  let over = false;
  const close = () => {
    if (over) return;
    over = true;
    clearTimeout(timer);
    from.close();
    to.close();
    audio.pause();
    audio.srcObject = null;
  };
  const giveUp = () => {
    if (over) return;
    close();
    directly();
  };
  const timer = window.setTimeout(giveUp, IN_TIME_MS);
  from.onicecandidate = ({ candidate }) => { if (candidate) to.addIceCandidate(candidate).catch(() => {}); };
  to.onicecandidate = ({ candidate }) => { if (candidate) from.addIceCandidate(candidate).catch(() => {}); };
  to.ontrack = ({ streams: [played] }) => {
    audio.srcObject = played;
    audio.play().catch(giveUp);
  };
  to.onconnectionstatechange = () => {
    if (to.connectionState === 'connected') clearTimeout(timer);
    else if (to.connectionState === 'failed') giveUp();
  };
  const connect = async () => {
    stream.getTracks().forEach((track) => from.addTrack(track, stream));
    await from.setLocalDescription();
    await to.setRemoteDescription(from.localDescription!);
    await to.setLocalDescription();
    await from.setRemoteDescription(to.localDescription!);
  };
  connect().catch(giveUp);
  return { close };
}
