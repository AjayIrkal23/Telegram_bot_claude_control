import { ChangeSet, Text } from '@codemirror/state';
import { diff } from '@codemirror/merge';

/** What of a file is not in its lines: how they end, and the mark that may stand at the beginning. */
export type Shape = { eol: '\n' | '\r\n'; bom: boolean };

/**
 * A text from the PC as the editor holds it. Only a file whose lines all end with CRLF is taken apart there; in one with both kinds the odd ones stay as signs in
 * their line, so that nothing changes that he did not touch. `EditorState.lineSeparator` is not used: with it CodeMirror takes a pasted "\n" for a letter.
 */
export function take(text: string): { doc: Text; shape: Shape } {
  const bom = text.startsWith('\ufeff');
  const body = bom ? text.slice(1) : text;
  const eol = body.includes('\r\n') && !/(^|[^\r])\n/.test(body) ? '\r\n' : '\n';
  return { doc: Text.of(body.split(eol)), shape: { eol, bom } };
}

/** And back, to the byte. */
export const give = (doc: Text, { eol, bom }: Shape): string => (bom ? '\ufeff' : '') + doc.sliceString(0, doc.length, eol);

/** What makes `next` out of `now`, in small pieces, so that the cursor, the folds and what he sees stay where they are. */
export function changesTo(now: Text, next: Text): ChangeSet {
  const parts = diff(now.toString(), next.toString(), { scanLimit: 500, timeout: 200 })
    .map(({ fromA, toA, fromB, toB }) => ({ from: fromA, to: toA, insert: next.slice(fromB, toB) }));
  const set = ChangeSet.of(parts, now.length);
  return set.apply(now).eq(next) ? set : ChangeSet.of({ from: 0, to: now.length, insert: next }, now.length);
}

export const LIMIT = 2 * 1024 * 1024;
/** A message to the PC may hold 4 MiB (contracts 5); a longer one would end the connection. */
const MESSAGE = 4 * 1024 * 1024 - 16 * 1024;

const bytes = (text: string): number => new TextEncoder().encode(text).length;

/** Why this text cannot be sent, or ''. `most`: what root takes is less. */
export function tooLong(text: string, most = LIMIT): string {
  if (most < LIMIT) return bytes(text) > most ? `This text is longer than the ${most / 1024} KB that can be saved here.` : '';
  if (text.length * 6 <= LIMIT) return '';                    // JSON writes no letter with more than six
  if (bytes(text) > LIMIT) return 'The editor saves up to 2 MB, and this text is longer.';
  return bytes(JSON.stringify(text)) > MESSAGE ? 'This text holds too many special signs to be sent in one piece.' : '';
}

export async function sha256(text: string): Promise<string> {
  const sum = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return Array.from(new Uint8Array(sum), (byte) => byte.toString(16).padStart(2, '0')).join('');
}
