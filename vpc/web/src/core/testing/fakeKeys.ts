import { b64u, lp, unb64u, utf8, type Bytes } from '../lib/bytes.ts';
import type { Reply, Seal } from '../types/wire.ts';

/** The PC's half of the cryptography (contracts 5, 6), for the fake PC. Written from the contract, not from the app's half. */
export type RootKey = { priv: CryptoKey; pub: Bytes };
export type Opened = { plain: Record<string, any>; reply: (answer: object) => Promise<Reply> };

export async function makeRootKey(): Promise<RootKey> {
  const pair = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  return { priv: pair.privateKey, pub: new Uint8Array(await crypto.subtle.exportKey('raw', pair.publicKey)) };
}

export async function verify(pub: Bytes, sig: string, data: Bytes): Promise<boolean> {
  const key = await crypto.subtle.importKey('raw', pub, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['verify']);
  return crypto.subtle.verify({ name: 'ECDSA', hash: 'SHA-256' }, key, unb64u(sig), data);
}

/** The login PC's key for passes (25.3). */
export async function makeLoginKey(): Promise<{ priv: CryptoKey; pub: Bytes }> {
  const pair = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
  return { priv: pair.privateKey, pub: new Uint8Array(await crypto.subtle.exportKey('raw', pair.publicKey)) };
}

export const signWith = async (key: CryptoKey, data: Bytes): Promise<string> =>
  b64u(await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, key, data));

/** The name and password of a `login` (25.2), bound to the nonce of the socket and to the browser's key. */
export async function unsealLogin(root: RootKey, nonce: Bytes, host: string, pub: Bytes, seal: Seal): Promise<Record<string, unknown>> {
  const eph = await crypto.subtle.importKey('raw', unb64u(seal.epk), { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  const ikm = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: eph }, root.priv, 256));
  const plain = await crypto.subtle.decrypt(
    { name: 'AES-GCM', iv: unb64u(seal.iv), additionalData: lp('vpc1 login', host, pub) }, await hkdf(ikm, nonce, 'vpc1 login'), unb64u(seal.ct));
  return JSON.parse(new TextDecoder().decode(plain));
}

async function hkdf(ikm: Bytes, salt: Bytes, info: string): Promise<CryptoKey> {
  const base = await crypto.subtle.importKey('raw', ikm, 'HKDF', false, ['deriveKey']);
  return crypto.subtle.deriveKey({ name: 'HKDF', hash: 'SHA-256', salt, info: utf8(info) }, base,
    { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
}

/** Opens a seal; throws when anything in it was changed. */
export async function unseal(root: RootKey, sid: string, host: string, seal: Seal): Promise<Opened> {
  const eph = await crypto.subtle.importKey('raw', unb64u(seal.epk), { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  const ikm = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: eph }, root.priv, 256));
  const salt = unb64u(sid);
  const plain = await crypto.subtle.decrypt(
    { name: 'AES-GCM', iv: unb64u(seal.iv), additionalData: lp('vpc1 seal', host) }, await hkdf(ikm, salt, 'vpc1 seal'), unb64u(seal.ct));
  return {
    plain: JSON.parse(new TextDecoder().decode(plain)),
    reply: async (answer) => {
      const iv = crypto.getRandomValues(new Uint8Array(12));
      const ct = await crypto.subtle.encrypt(
        { name: 'AES-GCM', iv, additionalData: lp('vpc1 reply', host) }, await hkdf(ikm, salt, 'vpc1 seal reply'), utf8(JSON.stringify(answer)));
      return { iv: b64u(iv), ct: b64u(ct) };
    },
  };
}
