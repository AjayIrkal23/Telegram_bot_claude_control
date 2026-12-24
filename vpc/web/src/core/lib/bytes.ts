/** The byte forms of contracts 1 and 5.2. Free of the DOM: the fake PC of the tests runs in Node with it. */
export type Bytes = Uint8Array<ArrayBuffer>;

export const utf8 = (text: string): Bytes => new TextEncoder().encode(text) as Bytes;

export function concat(...parts: Uint8Array[]): Bytes {
  const out = new Uint8Array(parts.reduce((sum, part) => sum + part.length, 0));
  let at = 0;
  for (const part of parts) {
    out.set(part, at);
    at += part.length;
  }
  return out;
}

/** Each part preceded by its length as 2 bytes big-endian; text is UTF-8. */
export function lp(...parts: (string | Uint8Array)[]): Bytes {
  return concat(...parts.flatMap((part) => {
    const data = typeof part === 'string' ? utf8(part) : part;
    if (data.length > 0xffff) throw new RangeError('a part of lp() is longer than 65535 bytes');
    return [new Uint8Array([data.length >> 8, data.length & 255]), data];
  }));
}

export function b64u(data: Uint8Array | ArrayBuffer): string {
  const bytes = data instanceof Uint8Array ? data : new Uint8Array(data);
  let text = '';
  for (const byte of bytes) text += String.fromCharCode(byte);
  return btoa(text).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '');
}

export function unb64u(text: string): Bytes {
  if (!/^[A-Za-z0-9_-]*$/.test(text) || text.length % 4 === 1) throw new TypeError('not base64url');
  return Uint8Array.from(atob(text.replaceAll('-', '+').replaceAll('_', '/')), (c) => c.charCodeAt(0));
}

const BASE32 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
export const CODE_LENGTH = 26;

/** What he typed, pasted or scanned, as the characters of a pairing code. A code has no 0, 1 or 8: they are misread letters. */
export function cleanCode(text: string): string {
  return text.toUpperCase().replaceAll('0', 'O').replaceAll('1', 'I').replaceAll('8', 'B').replace(/[^A-Z2-7]/g, '');
}

export const groupCode = (code: string): string => code.replace(/(.{4})(?=.)/g, '$1 ');

/** The 16 bytes of a pairing code, or null when it is not one. */
export function codeBytes(text: string): Bytes | null {
  const code = cleanCode(text);
  if (code.length !== CODE_LENGTH) return null;
  const out = new Uint8Array(16);
  let bits = 0;
  let value = 0;
  let at = 0;
  for (const char of code) {
    value = ((value << 5) | BASE32.indexOf(char)) & 0xfff;
    bits += 5;
    if (bits >= 8) {
      bits -= 8;
      out[at++] = (value >> bits) & 255;
    }
  }
  return value & ((1 << bits) - 1) ? null : out;   // two bits are left over; in a real code they are 0
}
