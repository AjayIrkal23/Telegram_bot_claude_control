// The browser's side of contracts 5 and 6, with the same WebCrypto calls that the app uses, driven by the tests:
// one JSON request a line on stdin, one JSON answer a line on stdout. Keys stay in here under a name.
import { createInterface } from "node:readline";
import { webcrypto } from "node:crypto";

const { subtle } = webcrypto;
const utf8 = new TextEncoder();
const P256 = { name: "ECDSA", namedCurve: "P-256" };
const SIGN = { name: "ECDSA", hash: "SHA-256" };
const keys = new Map(); // name -> device key pair
const seals = new Map(); // epk -> what opens its reply
const passkeys = new Map(); // name -> {pair, alg, id, count}

const b64u = (bytes) => Buffer.from(bytes).toString("base64url");
const raw = (text) => new Uint8Array(Buffer.from(text, "base64url"));
const bytes = (part) => (typeof part === "string" ? utf8.encode(part) : part);
const sha256 = async (data) => new Uint8Array(await subtle.digest("SHA-256", bytes(data)));
const random = (size) => webcrypto.getRandomValues(new Uint8Array(size));

function lp(...parts) {
  const out = [];
  for (const part of parts.map(bytes)) out.push(part.length >> 8, part.length & 255, ...part);
  return new Uint8Array(out);
}

async function key(name) {
  if (!keys.has(name)) {
    const pair = await subtle.generateKey(P256, false, ["sign", "verify"]);
    keys.set(name, { pair, pub: new Uint8Array(await subtle.exportKey("raw", pair.publicKey)) });
  }
  return keys.get(name);
}

const sign = async (name, message) => b64u(await subtle.sign(SIGN, (await key(name)).pair.privateKey, message));

async function hmac(secret, message) {
  const mac = await subtle.importKey("raw", secret, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return b64u(await subtle.sign("HMAC", mac, message));
}

function code(text) {
  let bits = 0n;
  for (const letter of text) bits = (bits << 5n) | BigInt("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(letter));
  return new Uint8Array(Buffer.from((bits >> 2n).toString(16).padStart(32, "0"), "hex"));
}

const aes = async (ikm, sid, info, use) =>
  subtle.deriveKey({ name: "HKDF", hash: "SHA-256", salt: raw(sid), info: utf8.encode(info) }, ikm,
    { name: "AES-GCM", length: 256 }, false, [use]);

async function exchange(root_pub) {
  const eph = await subtle.generateKey({ name: "ECDH", namedCurve: "P-256" }, false, ["deriveBits"]);
  const root = await subtle.importKey("raw", raw(root_pub), { name: "ECDH", namedCurve: "P-256" }, false, []);
  const bits = await subtle.deriveBits({ name: "ECDH", public: root }, eph.privateKey, 256);
  const ikm = await subtle.importKey("raw", bits, "HKDF", false, ["deriveKey"]);
  return { ikm, epk: b64u(await subtle.exportKey("raw", eph.publicKey)) };
}

async function seal({ root_pub, sid, host, plain }) {
  const { ikm, epk } = await exchange(root_pub);
  const iv = random(12);
  const ct = await subtle.encrypt({ name: "AES-GCM", iv, additionalData: lp("vpc1 seal", host) },
    await aes(ikm, sid, "vpc1 seal", "encrypt"), utf8.encode(JSON.stringify(plain)));
  seals.set(epk, { ikm, sid, host });
  return { epk, iv: b64u(iv), ct: b64u(ct) };
}

// The name and password of a `login` (contracts 25.2): bound to the nonce of the socket and to this browser's key
async function loginSeal({ name, root_pub, host, nonce, user, password }) {
  const { ikm, epk } = await exchange(root_pub);
  const how = { name: "HKDF", hash: "SHA-256", salt: raw(nonce), info: utf8.encode("vpc1 login") };
  const made = await subtle.deriveKey(how, ikm, { name: "AES-GCM", length: 256 }, false, ["encrypt"]);
  const iv = random(12);
  const ct = await subtle.encrypt({ name: "AES-GCM", iv, additionalData: lp("vpc1 login", host, (await key(name)).pub) },
    made, utf8.encode(JSON.stringify({ user, password })));
  return { epk, iv: b64u(iv), ct: b64u(ct) };
}

async function openReply({ epk, reply }) {
  const { ikm, sid, host } = seals.get(epk);
  const text = await subtle.decrypt({ name: "AES-GCM", iv: raw(reply.iv), additionalData: lp("vpc1 reply", host) },
    await aes(ikm, sid, "vpc1 seal reply", "decrypt"), raw(reply.ct));
  return JSON.parse(Buffer.from(text).toString());
}

// An authenticator: signatures as WebAuthn has them (DER for ES256), flags and counter as the test wants them
function der(signature) {
  const number = (part) => {
    let at = 0;
    while (at < part.length - 1 && part[at] === 0) at += 1;
    const body = part[at] & 0x80 ? [0, ...part.slice(at)] : [...part.slice(at)];
    return [2, body.length, ...body];
  };
  const both = [...number(signature.slice(0, 32)), ...number(signature.slice(32))];
  return new Uint8Array([0x30, both.length, ...both]);
}

const authData = async (rp, flags, count) =>
  [...(await sha256(rp)), flags, (count >> 24) & 255, (count >> 16) & 255, (count >> 8) & 255, count & 255];

const clientData = (type, challenge, origin, more) =>
  utf8.encode(JSON.stringify({ type, challenge, origin, crossOrigin: false, ...more }));

async function passkeyCreate({ name, challenge, origin, rp, flags = 0x45, rsa = false, more = {} }) {
  const how = rsa
    ? { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]) }
    : P256;
  const pair = await subtle.generateKey(how, false, ["sign", "verify"]);
  const id = random(32);
  passkeys.set(name, { pair, id, rsa });
  const data = [...(await authData(rp, flags, 0)), ...random(16), 0, id.length, ...id, 0xa0];
  return { cred_id: b64u(id), spki: b64u(await subtle.exportKey("spki", pair.publicKey)), alg: rsa ? -257 : -7,
    client_data: b64u(clientData("webauthn.create", challenge, origin, more)), auth_data: b64u(new Uint8Array(data)) };
}

async function passkeyGet({ name, challenge, origin, rp, flags = 0x05, count = 0, more = {} }) {
  const { pair, id, rsa } = passkeys.get(name);
  const client = clientData("webauthn.get", challenge, origin, more);
  const data = new Uint8Array(await authData(rp, flags, count));
  const message = new Uint8Array([...data, ...(await sha256(client))]);
  const made = new Uint8Array(await subtle.sign(rsa ? "RSASSA-PKCS1-v1_5" : SIGN, pair.privateKey, message));
  return { id: b64u(id), client_data: b64u(client), auth_data: b64u(data), signature: b64u(rsa ? made : der(made)) };
}

const calls = {
  pub: async ({ name }) => b64u((await key(name)).pub),
  device: async ({ name }) => Buffer.from(await sha256((await key(name)).pub)).toString("hex").slice(0, 16),
  pair_mac: async ({ name, host, secret }) => hmac(code(secret), lp("vpc1 pair", host, (await key(name)).pub)),
  pair_ok: async ({ name, host, secret, root_pub }) =>
    hmac(code(secret), lp("vpc1 pair ok", host, (await key(name)).pub, raw(root_pub))),
  auth: async ({ name, host, nonce }) => sign(name, lp("vpc1 auth", host, raw(nonce))),
  resume: async ({ name, host, nonce, req }) => sign(name, lp("vpc1 web resume", host, raw(nonce), req)),
  act: async ({ name, host, body }) => sign(name, lp("vpc1 act", host, await sha256(body))),
  commit: async ({ name, host, n_b }) => b64u(await sha256(lp("vpc1 web commit", host, (await key(name)).pub, raw(n_b)))),
  number: async ({ name, host, n_b, root_pub, nonce_p }) => {
    const both = lp("vpc1 web pair", host, (await key(name)).pub, raw(n_b), raw(root_pub), raw(nonce_p));
    const digest = await sha256(lp("vpc1 web number", both));
    const number = new DataView(digest.buffer).getBigUint64(0) % 100000000n;
    return number.toString().padStart(8, "0").replace(/(\d{4})/, "$1 ");
  },
  login_try: async ({ name, host, nonce }) => sign(name, lp("vpc1 login try", host, raw(nonce))),
  login_seal: loginSeal,
  seal,
  open_reply: openReply,
  passkey_create: passkeyCreate,
  passkey_get: passkeyGet,
};

for await (const line of createInterface({ input: process.stdin })) {
  const { call, ...given } = JSON.parse(line);
  try {
    console.log(JSON.stringify({ ok: await calls[call](given) }));
  } catch (error) {
    console.log(JSON.stringify({ error: String(error) }));
  }
}
