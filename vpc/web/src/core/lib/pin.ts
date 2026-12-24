import type { Bytes } from './bytes.ts';

const MAX = 32;

/**
 * The PIN while it is being typed. Bytes, never a string: a string cannot be wiped and would stay in memory. Nothing
 * reads them but `take`, which hands them to the seal and leaves nothing here.
 */
export class PinBuffer {
  #bytes = new Uint8Array(MAX * 4);
  #ends: number[] = [];

  get length(): number { return this.#ends.length; }

  push(char: string): boolean {
    if (this.length >= MAX || !/^[^\p{C}]$/u.test(char)) return false;
    const start = this.#ends.at(-1) ?? 0;
    const { written } = new TextEncoder().encodeInto(char, this.#bytes.subarray(start));
    this.#ends.push(start + written);
    return true;
  }

  pop(): void {
    if (!this.length) return;
    const end = this.#ends.pop()!;
    this.#bytes.fill(0, this.#ends.at(-1) ?? 0, end);
  }

  clear(): void {
    this.#bytes.fill(0);
    this.#ends = [];
  }

  take(): Bytes {
    const copy = this.#bytes.slice(0, this.#ends.at(-1) ?? 0);
    this.clear();
    return copy;
  }

  /** Moves what was typed there to here. */
  takeOver(other: PinBuffer): void {
    this.#bytes.set(other.#bytes);
    this.#ends = [...other.#ends];
    other.clear();
  }

  sameAs(other: PinBuffer): boolean {
    return this.length === other.length && this.#bytes.every((byte, i) => byte === other.#bytes[i]);
  }

  /** Why this cannot be a new PIN (contracts 7), or null. The PC checks it again. */
  weakness(): string | null {
    if (this.length < 6) return 'At least 6 characters.';
    const used = this.#bytes.subarray(0, this.#ends.at(-1));
    const steps = new Set(Array.from(used.subarray(1), (byte, i) => byte - used[i]));
    if (steps.size === 1 && steps.has(0)) return 'Not one character repeated.';
    if (steps.size === 1 && (steps.has(1) || steps.has(-1))) return 'Not a straight run like 123456.';
    return null;
  }
}
