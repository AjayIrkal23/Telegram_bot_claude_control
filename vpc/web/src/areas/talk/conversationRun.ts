import { VpcError } from '../../core/net/error.ts';
import { isVisible } from '../../core/state/visible.ts';
import { platform } from '../../core/telegram/telegram.ts';
import type { Link } from '../../core/types/link.ts';
import { openPlayer, type Player } from '../screen/sound/player.ts';
import { takeCare } from './conversationCare.ts';
import { Dialer } from './conversationDial.ts';
import { NORMAL } from './line/wire.ts';
import { asCall } from './sound/asCall.ts';
import { canTalk, openMicrophone, type Microphone, type Refusal } from './sound/microphone.ts';
import type { FromPc, TalkState } from './types.ts';

const AHEAD = { from: 0.1, to: 0.4 };
const PAUSE_MS = 60_000;
const PC_FIRST_MS = 2000;             // the PC ends a pause itself: it shall say so first, and Activity then names it

/** One conversation, from the tap to its end. Every end goes through `#finish`, whatever its cause. */
export class Conversation {
  over = false;
  #state: TalkState;
  #publish: (state: TalkState) => void;
  #dialer: Dialer;
  #care: ReturnType<typeof takeCare> | null = null;
  #mic: Microphone | null = null;
  #player: Player | null = null;
  #call: { close(): void } | null = null;
  #ready = false;                     // the microphone is there, so the PC may be asked
  #pcWeak = false;
  #volume: number | null = null;      // what he has set in this conversation
  #unsaid = false;
  #hiddenAt = 0;
  #pause = 0;

  constructor(link: Link, name: string | undefined, publish: (state: TalkState) => void) {
    this.#publish = publish;
    this.#state = { pc: link.pc.name, step: 'asking', room: 'on', muted: false, weak: false, idle: false, since: null, volume: null, speakerMuted: false };
    this.#dialer = new Dialer(link, name, {
      opening: () => this.#anew(),
      message: (message) => this.#heard(message),
      voice: (packet) => { this.#dialer.proven(); if (isVisible()) this.#player?.put(packet); },
      rate: (kbit) => this.#mic?.rate(kbit),
      lost: () => this.#lost(),
      over: (why) => this.#finish(why instanceof VpcError && why.code === 'cancelled' ? 'ended' : why),
    });
    publish(this.#state);
  }

  get pc(): string { return this.#state.pc; }

  async start(): Promise<void> {
    if (!canTalk()) { this.#finish('old_browser'); return; }
    try { this.#open(); } catch { this.#finish(new VpcError('failed', 'The sound of this device cannot be started.')); return; }
    try { await this.#mic!.ready; } catch (why) { this.#finish(why as Refusal); return; }
    if (this.over) return;
    this.#ready = true;
    this.#set({ step: 'calling' });
    await this.#dialer.call(false);
  }

  end(): void {
    this.#dialer.line?.send({ t: 'end' });
    this.#finish('ended');
  }

  mute(on: boolean): void {
    this.#mic?.mute(on);
    this.#set({ muted: on });
  }

  volume(value: number): void {
    if (this.over) return;
    this.#volume = Math.min(1, Math.max(0.4, value));
    this.#unsaid = true;
    this.#set({ volume: this.#volume });
    this.#sayVolume();
  }

  /** The tap: all of this runs before anything is waited for. */
  #open(): void {
    this.#mic = openMicrophone({
      packet: (packet) => { if (isVisible()) this.#dialer.line?.put(packet); },
      lost: () => this.#finish('microphone_gone'),
      failed: () => this.#finish(new VpcError('failed', 'This device cannot send your voice.')),
    });
    this.#player = openPlayer(() => this.#finish(new VpcError('failed', 'This app cannot play the sound.')), {
      channels: 1,
      ahead: AHEAD,
      ...(platform === 'android' ? { into: (stream: MediaStream, directly: () => void) => { this.#call = asCall(stream, directly); } } : {}),
    });
    this.#care = takeCare({
      here: () => this.#dialer.line?.send({ t: 'here' }) ?? false,
      idle: (on) => { this.#set({ idle: on }); if (on) this.#mic?.beep(); },
      hidden: () => this.#hide(),
      back: () => void this.#back(),
    });
  }

  #heard(message: FromPc): void {
    this.#dialer.proven();
    this.#care?.said();
    if (message.t === 'error') { this.#finish(new VpcError(message.code, message.msg)); return; }
    if (message.t === 'closed') { this.#finish(message.reason); return; }
    if (message.t === 'volume') this.#set({ volume: message.value, speakerMuted: message.muted });
    if (message.t === 'state') {
      this.#pcWeak = message.weak;
      this.#set({ step: isVisible() ? message.phase : 'paused', room: message.room, since: this.#state.since ?? message.since });
      this.#sayVolume();
    }
    this.#set({ weak: this.#pcWeak || Boolean(this.#dialer.line?.weak) });
  }

  /** Only while the PC is open, and once more on each new line. */
  #sayVolume(): void {
    if (this.#unsaid && this.#state.step === 'open' && this.#dialer.line?.send({ t: 'volume', value: this.#volume! })) this.#unsaid = false;
  }

  #anew(): void {
    this.#pcWeak = false;
    this.#unsaid = this.#volume !== null;
    this.#mic?.rate(NORMAL);
    this.#set({ weak: false });
  }

  #lost(): void {
    if (!isVisible()) return;                              // on return
    this.#set({ step: 'waiting', weak: false });
    this.#dialer.redial();
  }

  #hide(): void {
    this.#hiddenAt = Date.now();
    this.#pause = window.setTimeout(() => this.#finish('paused'), PAUSE_MS + PC_FIRST_MS);
    this.#dialer.pause();
    if (this.#state.step !== 'asking' && this.#state.step !== 'calling') this.#set({ step: 'paused' });
  }

  async #back(): Promise<void> {
    clearTimeout(this.#pause);
    if (Date.now() - this.#hiddenAt >= PAUSE_MS) { this.#finish('paused'); return; }
    this.#mic?.resume();
    if (!this.#ready) return;                              // still asking: `start` goes on by itself
    if (!await this.#mic!.heal() || this.over || !isVisible()) return;
    if (this.#state.step === 'paused' && !this.#dialer.line) this.#set({ step: 'waiting' });
    this.#dialer.resume();
  }

  /** A microphone that stays open here is as wrong as one at the PC. */
  #finish(why: NonNullable<TalkState['over']>): void {
    if (this.over) return;
    clearTimeout(this.#pause);
    this.#care?.end();
    this.#dialer.stop();
    this.#mic?.close();
    this.#player?.close();
    this.#call?.close();
    this.#set({ step: 'over', over: why, idle: false, weak: false });
    this.over = true;
  }

  #set(patch: Partial<TalkState>): void {
    if (this.over) return;
    this.#state = { ...this.#state, ...patch };
    this.#publish(this.#state);
  }
}
