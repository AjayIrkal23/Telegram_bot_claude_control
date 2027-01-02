// The same requests as browser.mjs answers, but every one of them goes through the app's own cryptography: what
// web/src/core/lib makes has to be what vpc-root takes. One JSON request a line on stdin, one answer a line on stdout.
import { createInterface } from "node:readline";
import { b64u, codeBytes, lp, unb64u, utf8 } from "../../web/src/core/lib/bytes.ts";
import { deviceId, hmac, makeDeviceKey, seal, sha256, sign, webNumber } from "../../web/src/core/lib/crypto.ts";

const keys = new Map(); // name -> the app's device key, whose private half cannot be read out
const opens = new Map(); // epk -> what opens the reply of that seal

async function key(name) {
  if (!keys.has(name)) keys.set(name, await makeDeviceKey());
  return keys.get(name);
}

const signed = async (name, message) => sign(await key(name), message);

const calls = {
  pub: async ({ name }) => b64u((await key(name)).pub),
  device: async ({ name }) => deviceId((await key(name)).pub),
  pair_mac: async ({ name, host, secret }) => hmac(codeBytes(secret), lp("vpc1 pair", host, (await key(name)).pub)),
  pair_ok: async ({ name, host, secret, root_pub }) =>
    hmac(codeBytes(secret), lp("vpc1 pair ok", host, (await key(name)).pub, unb64u(root_pub))),
  auth: async ({ name, host, nonce }) => signed(name, lp("vpc1 auth", host, unb64u(nonce))),
  act: async ({ name, host, body }) => signed(name, lp("vpc1 act", host, await sha256(utf8(body)))),
  commit: async ({ name, host, n_b }) =>
    b64u(await sha256(lp("vpc1 web commit", host, (await key(name)).pub, unb64u(n_b)))),
  number: async ({ name, host, n_b, root_pub, nonce_p }) =>
    webNumber(host, (await key(name)).pub, unb64u(n_b), unb64u(root_pub), unb64u(nonce_p)),
  seal: async ({ root_pub, sid, host, plain: { n, pin, new_pin: newPin, ...rest } }) => {
    const bytes = { ...(pin && { pin: utf8(pin) }), ...(newPin && { new_pin: utf8(newPin) }) };
    const made = await seal(unb64u(root_pub), sid, host, n, { ...rest, ...bytes });
    opens.set(made.seal.epk, made.open);
    return made.seal;
  },
  open_reply: async ({ epk, reply }) => opens.get(epk)(reply),
};

for await (const line of createInterface({ input: process.stdin })) {
  const { call, ...given } = JSON.parse(line);
  try {
    console.log(JSON.stringify({ ok: await calls[call](given) }));
  } catch (error) {
    console.log(JSON.stringify({ error: String(error) }));
  }
}
