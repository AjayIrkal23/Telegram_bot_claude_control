import type { VpcError } from '../../core/index.ts';
import { readMedia, SOUND, VIDEO } from './line/frames.ts';
import { Line } from './line/line.ts';
import { workingCodecs } from './picture/codecs.ts';
import { Decoder } from './picture/decoder.ts';
import { sameRate } from './picture/rate.ts';
import { openPlayer, type Player } from './sound/player.ts';
import type { Over, ViewerState } from './types/view.ts';
import type { ViewerNeed } from './types/viewer.ts';
import type { FromPc, Path, Rate, ToPc } from './types/wire.ts';

export type { ViewerNeed };

const WAITS_MS = [0, 1000, 2000, 5000, 10_000];
const STEADY_MS = 10_000;            // it ran for so long: the next break is a new one
const ANSWER_MS = 4000;
const LAYOUT_MS = 600;
const MOST_STOPS = 3;

export const BEFORE: ViewerState = {
  phase: 'connecting', over: null, text: '', control: null, others: false, direct: false, size: null, listening: false, clip: { asked: false, text: null },
};

/** One monitor of one PC, watched: gets the ticket, keeps the line and the decoder, and comes back by itself after every break. */
export class Viewer {
  /** Pictures and sound that came since he opened this monitor. */
  bytes = 0;
  /** Its page was left or shows another monitor: a late tap or answer opens no stream again. */
  gone = false;
  #need: ViewerNeed;
  #monitor: string;
  #state = BEFORE;
  #listeners = new Set<() => void>();
  #turn = 0;                         // counts the tries, so that a late answer to an old one is not heard
  #line: Line | null = null;
  #decoder: Decoder | null = null;
  #player: Player | null = null;
  #heardSound = -1;
  #timer = 0;
  #answer = 0;
  #breaks = 0;
  #liveAt = 0;
  #away = false;
  #why = '';
  #asked: Rate | null = null;        // what the stream was opened with

  constructor(monitor: string, need: ViewerNeed) { [this.#monitor, this.#need] = [monitor, need]; }

  get = (): ViewerState => this.#state;
  subscribe = (listener: () => void) => { this.#listeners.add(listener); return () => { this.#listeners.delete(listener); }; };
  #set(patch: Partial<ViewerState>): void {
    this.#state = { ...this.#state, ...patch };
    this.#listeners.forEach((listener) => listener());
  }

  send = (message: ToPc): void => { this.#line?.send(message); };
  position = (x: number, y: number, sure: boolean): void => { this.#line?.position(x, y, sure); };
  get full(): boolean { return this.#line?.full ?? false; }

  /** `asked`: he tapped for it. `softly`: what is said over the picture stays until the PC has answered. */
  async start(asked = false, softly = false): Promise<void> {
    if (this.gone) return;
    const turn = ++this.#turn;
    this.#drop();
    if (asked) this.#breaks = 0;
    const opening = { phase: 'connecting', over: null, text: '', direct: false, listening: false } as const;
    if (!softly || this.#away) this.#set(opening);
    if (this.#away) return;                                          // on return
    const { open, socket, direct, rate } = this.#need;
    const codecs = await (this.#need.codecs ?? workingCodecs)();
    if (turn !== this.#turn) return;
    if (!codecs.length) { this.#end('no_codec'); return; }
    let ticket: string;
    try {
      this.#asked = rate();
      ({ ticket } = await open({ monitor: this.#monitor, codecs, ...this.#asked, audio: false, rtc: Boolean(direct) }, asked));
    } catch (error) {
      if (turn === this.#turn) this.#refused(error as VpcError);
      return;
    }
    if (turn !== this.#turn) return;
    this.#why = '';
    if (softly) {
      this.#set(opening);
      if (this.#away) return;                                        // he has gone while the PC was asked
    }
    this.#decoder = new Decoder({
      draw: (picture) => { this.#need.paint(picture); if (this.#state.phase !== 'live') this.#live(); },
      ack: (seq, path) => this.#line?.ack(seq, path),
      ask: () => this.send({ t: 'keyframe' }),
      hopeless: () => this.#end('no_codec'),
    }, this.#need.engine);
    const mine = (use: (...got: any[]) => void) => (...got: any[]) => { if (turn === this.#turn) use(...got); };
    this.#line = new Line(socket(ticket), {
      message: mine((message: FromPc) => this.#heard(message)),
      media: mine((path: Path, buffer: ArrayBuffer) => this.#media(path, buffer)),
      direct: mine((on: boolean) => { if (on !== this.#state.direct) this.#set({ direct: on }); }),
      cut: mine(() => this.#need.release()),
      closed: mine(() => {
        if (this.#why) { this.#closed('stopped'); return; }           // the PC has said what is wrong, and hung up
        this.#drop();
        this.#again();
      }),
    }, direct, () => this.#need.held());
  }

  stop(): void {
    this.#turn += 1;
    if (this.#line) this.#need.release();
    this.#drop();
  }

  #drop(): void {
    clearTimeout(this.#timer);
    clearTimeout(this.#answer);
    const line = this.#line;
    this.#line = null;
    if (line) { this.#need.forget(); line.close(); }
    this.#decoder?.close();
    this.#decoder = null;
    this.#player?.close();
    this.#player = null;
    this.#heardSound = -1;
    if (this.#liveAt && performance.now() - this.#liveAt > STEADY_MS) this.#breaks = 0;
    this.#liveAt = 0;
    if (this.#state.clip.asked) this.#set({ clip: { asked: false, text: null } });      // the answer was on this line
  }

  #live(): void {
    this.#liveAt = performance.now();
    this.#set({ phase: 'live' });
    const now = this.#need.rate();
    if (!sameRate(now, this.#asked!)) this.send({ t: 'rate', ...now });        // he changed it before there was a line to say it on
  }

  #end(over: Over, text = ''): void {
    this.stop();
    this.#set({ phase: 'over', over, text: text || this.#why, others: false, direct: false, listening: false });
  }

  /** Tries once more: at once after a break, then slower and slower. The last picture stays, greyed. */
  #again(least = 0): void {
    const wait = Math.max(least, WAITS_MS[Math.min(this.#breaks, WAITS_MS.length - 1)]);
    this.#breaks += 1;
    this.#set({ phase: 'connecting', direct: false, listening: false, others: false });
    clearTimeout(this.#timer);
    this.#timer = window.setTimeout(() => void this.start(), wait);
  }

  #refused({ code, msg }: VpcError): void {
    if (code === 'locked' || code === 'cancelled') this.#end('app_locked');
    else if (code === 'offline' || code === 'timeout') this.#again(WAITS_MS[1]);
    else if (code === 'not_found') this.#end('monitor_gone', msg);
    else if (code === 'not_supported') this.#end('logout', msg);
    else this.#end('refused', msg);
    // Too many screens. After a change of network they are his own old ones, which the PC keeps for half a minute more.
    if (code === 'busy') this.#timer = window.setTimeout(() => void this.start(false, true), WAITS_MS[3]);
  }

  #media(path: Path, buffer: ArrayBuffer): void {
    this.bytes += buffer.byteLength;
    const media = readMedia(buffer);
    if (!media) return;
    this.#answered();
    if (media.kind === VIDEO) this.#decoder?.take(path, media);
    else if (media.kind === SOUND && media.seq > this.#heardSound) {
      this.#heardSound = media.seq;
      this.#player?.put(media.data);
    }
  }

  #heard(message: FromPc): void {
    this.#answered();
    switch (message.t) {
      case 'video': this.#set({ size: { w: message.w, h: message.h } }); this.#need.pointer(message); break;
      case 'pointer': case 'cursor': this.#need.pointer(message); break;
      case 'presence': this.#set({ others: message.local_input }); break;
      case 'control':
        if (!message.granted) this.#need.forget();
        this.#set({ control: message.granted ? null : message.reason ?? 'view_only' });
        break;
      case 'clip': clearTimeout(this.#answer); this.#set({ clip: { asked: false, text: message.text } }); break;
      case 'error':
        if (message.code === 'no_sound') { this.listen(false); this.#need.warn(message.msg); } else this.#why = message.msg;
        break;
      case 'closed': this.#closed(message.reason); break;
    }
  }

  #closed(reason: Extract<FromPc, { t: 'closed' }>['reason']): void {
    this.stop();
    if (reason === 'monitor_gone') this.#again(LAYOUT_MS);            // on the new layout, if it is still there
    else if (reason === 'stopped' && this.#breaks < MOST_STOPS) this.#again(WAITS_MS[1]);
    else this.#end(reason);
  }

  /** The app is hidden, or he is back. The PC stops and starts the picture; for its lock (contracts 7) a paused one is closed. */
  away(on: boolean): void {
    if (on === this.#away) return;
    this.#away = on;
    if (on) {
      if (this.#state.phase === 'over') return;                       // nothing runs; a wait for a free place ends in `start`
      // Not live yet: a pause would be lost, and the stream would run for nobody. It is asked for anew on return.
      if (this.#state.phase !== 'live') { this.stop(); return; }
      clearTimeout(this.#timer);
      this.#need.release();
      this.send({ t: 'pause' });
    } else if (this.#line) {
      this.#decoder?.again();
      this.send({ t: 'resume' });
      // A phone that slept has a socket that looks open and is not: then nothing comes.
      this.#timer = window.setTimeout(() => void this.start(), ANSWER_MS);
    } else if (this.#state.phase === 'connecting') void this.start();
  }

  #answered(): void { if (!this.#away && this.#line) clearTimeout(this.#timer); }

  /** Inside a tap: a browser lets sound begin only there. */
  listen(on: boolean): void {
    this.#player?.close();
    this.#player = null;
    if (on) {
      try { this.#player = (this.#need.player ?? openPlayer)(() => this.#deaf()); } catch { this.#deaf(); return; }
    }
    this.send({ t: 'audio', on });
    this.#set({ listening: on });
  }

  #deaf(): void {
    this.listen(false);
    this.#need.warn('This app cannot play the sound.');
  }

  copy(): void {
    this.#set({ clip: { asked: true, text: null } });
    this.send({ t: 'copy' });
    clearTimeout(this.#answer);
    this.#answer = window.setTimeout(() => this.#set({ clip: { asked: false, text: null } }), ANSWER_MS);
  }
}
