import { Order } from '../line/frames.ts';
import type { Media, Path } from '../types/wire.ts';
import { codecOf } from './codecs.ts';
import { openEngine, type Engine, type OpenEngine, type Picture } from './engine.ts';

export type DecoderEvents = {
  draw(picture: Picture): void;
  /** Drawn; the PC may send on. */
  ack(seq: number, path: Path): void;
  /** Only a whole picture helps now. */
  ask(): void;
  /** It fails again and again. */
  hopeless(): void;
};

const ASK_AGAIN_MS = 1000;
const MOST_FAILURES = 5;

/** From what comes over the line to what is drawn: in order, each one acknowledged, and anew from a whole picture after every break. */
export class Decoder {
  #on: DecoderEvents;
  #open: OpenEngine;
  #order = new Order();
  #engine: Engine | null = null;
  #codec = '';
  #path: Path = 'relay';
  #asked = -Infinity;
  #drawn = -1;
  #failures = 0;

  constructor(on: DecoderEvents, open: OpenEngine = openEngine) { [this.#on, this.#open] = [on, open]; }

  take(path: Path, media: Media): void {
    const { key, seq, data } = media;
    if (!key && !this.#engine) { this.#ask(); return; }
    const verdict = this.#order.take(path, media);
    if (verdict === 'broken') this.#ask();
    if (verdict !== 'fine') return;
    this.#path = path;
    if (key) {
      const codec = codecOf(data);
      if (!codec) { this.#fail(); return; }                     // without its head no decoder can start
      this.#asked = -Infinity;
      if (!this.#engine || codec !== this.#codec) {
        this.#close();
        this.#codec = codec;
      }
    }
    try {
      this.#engine ??= this.#start();
      this.#engine.put(data, key, seq);
    } catch {
      this.#fail();
    }
  }

  /** After the app was hidden: a browser may have taken the decoder away. The next picture has to be a whole one. */
  again(): void { this.#close(); }

  close(): void { this.#close(); }

  #start(): Engine {
    const mine: Engine = this.#open(this.#codec, (seq, picture) => {
      if (seq > this.#drawn) {
        this.#on.draw(picture);
        this.#drawn = seq;
      }
      picture.close();
      this.#failures = 0;
      this.#on.ack(seq, this.#path);
    }, () => { if (this.#engine === mine) this.#fail(); });
    return mine;
  }

  #fail(): void {
    this.#close();
    this.#failures += 1;
    if (this.#failures >= MOST_FAILURES) this.#on.hopeless();
    else this.#ask(true);
  }

  #ask(now = false): void {
    if (!now && performance.now() - this.#asked < ASK_AGAIN_MS) return;
    this.#asked = performance.now();
    this.#on.ask();
  }

  #close(): void {
    this.#engine?.close();
    this.#engine = null;
  }
}
