import { b64u, lp, unb64u, utf8, type Bytes } from './bytes.ts';
import type { DeviceKey, Proof, Reply, Seal, Sealed } from '../types/wire.ts';

/** The cryptography of contracts 5 and 6, with WebCrypto only. */
const EC = { name: 'ECDSA', namedCurve: 'P-256' } as const;
const DH = { name: 'ECDH', namedCurve: 'P-256' } as const;

export const random = (size: number): Bytes => crypto.getRandomValues(new Uint8Array(size));

export async function sha256(data: Bytes): Promise<Bytes> {
  return new Uint8Array(await crypto.subtle.digest('SHA-256', data));
}

export async function makeDeviceKey(): Promise<DeviceKey> {
  const pair = await crypto.subtle.generateKey(EC, false, ['sign', 'verify']);
  return { priv: pair.privateKey, pub: new Uint8Array(await crypto.subtle.exportKey('raw', pair.publicKey)) };
}

export async function deviceId(pub: Bytes): Promise<string> {
  return Array.from((await sha256(pub)).slice(0, 8), (byte) => byte.toString(16).padStart(2, '0')).join('');
}

export async function sign(key: DeviceKey, data: Bytes): Promise<string> {
  return b64u(await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, key.priv, data));
}

export async function hmac(secret: Bytes, data: Bytes): Promise<string> {
  const key = await crypto.subtle.importKey('raw', secret, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  return b64u(await crypto.subtle.sign('HMAC', key, data));
}

/** The eight digits that a browser shows and he types on his phone (contracts 5.3). */
export async function webNumber(host: string, pub: Bytes, nB: Bytes, rootPub: Bytes, nonceP: Bytes): Promise<string> {
  const pair = lp('vpc1 web pair', host, pub, nB, rootPub, nonceP);
  const digest = await sha256(lp('vpc1 web number', pair));
  const digits = (new DataView(digest.buffer).getBigUint64(0) % 100_000_000n).toString().padStart(8, '0');
  return `${digits.slice(0, 4)} ${digits.slice(4)}`;
}

/** Between quotes, with `"` and `\` escaped: so the bytes of a PIN stand inside a JSON text without ever being a string. */
function quoted(bytes: Uint8Array): number[] {
  const out = [0x22];
  for (const byte of bytes) {
    if (byte === 0x22 || byte === 0x5c) out.push(0x5c);
    out.push(byte);
  }
  out.push(0x22);
  return out;
}

function plaintext(n: number, { pin, new_pin, ...rest }: Proof): Bytes {
  const parts = [...utf8(JSON.stringify({ n, ...rest }).slice(0, -1))];
  for (const [name, value] of [['pin', pin], ['new_pin', new_pin]] as const) {
    if (value) parts.push(...utf8(`,"${name}":`), ...quoted(value));
  }
  const out = Uint8Array.from([...parts, 0x7d]);
  parts.fill(0);
  return out;
}

/**
 * Seals a proof to vpc-root's key (contracts 6.1) and wipes the PIN bytes it was given. What stays behind can open the
 * answer but not the seal: only the key for the reply is kept, and it cannot be read out.
 */
export async function seal(rootPub: Bytes, sid: string, host: string, n: number, proof: Proof): Promise<Sealed> {
  const plain = plaintext(n, proof);
  proof.pin?.fill(0);
  proof.new_pin?.fill(0);
  const { sealed, derive } = await encryptTo(rootPub, unb64u(sid), 'vpc1 seal', lp('vpc1 seal', host), plain);
  const replyKey = await derive('vpc1 seal reply', 'decrypt');
  return { seal: sealed, open: (reply) => openReply(replyKey, host, reply) };
}

/**
 * The name and the password of a login, sealed to vpc-root's key and bound to the nonce of this socket and to this
 * browser's key (contracts 25.2): nobody in between can hand it in again, or for a key of his own.
 */
export async function sealLogin(
  rootPub: Bytes, nonce: Bytes, host: string, pub: Bytes, user: string, password: string,
): Promise<Seal> {
  return (await encryptTo(rootPub, nonce, 'vpc1 login', lp('vpc1 login', host, pub), utf8(JSON.stringify({ user, password })))).sealed;
}

/** ECDH with vpc-root's key, then AES-GCM; `plain` is wiped. */
async function encryptTo(rootPub: Bytes, salt: Bytes, info: string, aad: Bytes, plain: Bytes) {
  try {
    const root = await crypto.subtle.importKey('raw', rootPub, DH, false, []);
    const eph = await crypto.subtle.generateKey(DH, false, ['deriveBits']);
    const ikm = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: root }, eph.privateKey, 256));
    const base = await crypto.subtle.importKey('raw', ikm, 'HKDF', false, ['deriveKey']);
    ikm.fill(0);
    const derive = (of: string, use: KeyUsage) => crypto.subtle.deriveKey(
      { name: 'HKDF', hash: 'SHA-256', salt, info: utf8(of) }, base, { name: 'AES-GCM', length: 256 }, false, [use]);
    const iv = random(12);
    const ct = await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: aad }, await derive(info, 'encrypt'), plain);
    const epk = b64u(await crypto.subtle.exportKey('raw', eph.publicKey));
    return { sealed: { epk, iv: b64u(iv), ct: b64u(ct) }, derive };
  } finally {
    plain.fill(0);
  }
}

async function openReply(key: CryptoKey, host: string, reply: Reply): Promise<Record<string, unknown>> {
  const plain = await crypto.subtle.decrypt(
    { name: 'AES-GCM', iv: unb64u(reply.iv), additionalData: lp('vpc1 reply', host) }, key, unb64u(reply.ct));
  return JSON.parse(new TextDecoder().decode(plain));
}
