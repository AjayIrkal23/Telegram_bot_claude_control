import { canPeer, openPeer } from '../../../core/net/peer.ts';
import type { RtcFields } from '../types/wire.ts';

/** The screen's three channels on the direct path (core/net/peer.ts). */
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

export const canGoDirect = (): boolean => canPeer();

export function openDirect(on: DirectEvents): Direct {
  let video!: RTCDataChannel;
  let ctl!: RTCDataChannel;
  let move!: RTCDataChannel;
  const peer = openPeer(on, (connection) => {
    video = connection.createDataChannel('video');
    ctl = connection.createDataChannel('ctl');
    move = connection.createDataChannel('move', { ordered: false, maxRetransmits: 0 });
    video.binaryType = 'arraybuffer';
    return [video, ctl];
  });
  video.onmessage = ({ data }) => { if (!peer.over && data instanceof ArrayBuffer) on.part(data); };
  ctl.onmessage = ({ data }) => { if (!peer.over && typeof data === 'string') on.message(data); };

  return {
    get ready() { return peer.ready; },
    get waiting() { return ctl.bufferedAmount + move.bufferedAmount; },
    hear: peer.hear,
    send: (text) => ctl.send(text),
    toss: (text) => (move.readyState === 'open' ? move : ctl).send(text),
    close: peer.close,
  };
}
