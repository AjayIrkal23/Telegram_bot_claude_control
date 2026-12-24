import { concat } from '../../../../core/lib/bytes.ts';
import { sha256 } from './hash.ts';

export const BLOCK = 4 << 20;

let last: Promise<unknown> = Promise.resolve();

/**
 * The checksum of a file (contracts 22.6), the same as `vpc/agent/transfersum.py`: SHA-256 over the SHA-256 of each block of 4 MiB. The browser can only hash
 * what lies in memory, so there is never more than one block of one file in it, however large and however many the files are: one file after the other.
 * `signal` ends it, also while it waits. Throws when the file cannot be read any more.
 */
export function sumOf(file: Blob, signal?: AbortSignal): Promise<string> {
  const mine = last.then(async () => {
    const blocks: Uint8Array[] = [];
    for (let at = 0; at < file.size; at += BLOCK) {
      signal?.throwIfAborted();
      blocks.push(new Uint8Array(await crypto.subtle.digest('SHA-256', await file.slice(at, at + BLOCK).arrayBuffer())));
    }
    return sha256(concat(...blocks));
  });
  last = mine.catch(() => {});
  return mine;
}
