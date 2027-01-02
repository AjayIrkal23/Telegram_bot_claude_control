/** What a field for a pairing code takes of what was typed or pasted into it: out of a whole message too, when it holds a code. */
import { cleanCode, CODE_LENGTH, codeBytes, groupCode } from '../lib/bytes.ts';

// As a PC prints it: capitals and digits in fours, then two, with nothing of a word before or behind.
const PRINTED = /(?<![A-Za-z0-9])(?:[A-Z2-7]{4}[\s-]*){6}[A-Z2-7]{2}(?![A-Za-z0-9])/g;

export const NO_CODE = 'There is no pairing code in that text.';

/** The new content of the field, or null for a text without a code: the field then stays as it was. `before`: what stood in it. */
export function takeCode(value: string, before: string): string | null {
  const code = cleanCode(value);
  if (code.length > CODE_LENGTH) {
    const found = value.match(PRINTED)?.find((one) => codeBytes(one));
    if (found) return groupCode(cleanCode(found));
    if (value.length - before.length > 1) return null;          // one key in a full field is not a text
  }
  return groupCode(code.slice(0, CODE_LENGTH));
}
