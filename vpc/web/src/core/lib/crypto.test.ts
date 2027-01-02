import { execFileSync } from 'node:child_process';
import { expect, test } from 'vitest';
import { b64u, cleanCode, codeBytes, groupCode, lp, unb64u, utf8 } from './bytes.ts';
import { deviceId, hmac, makeDeviceKey, random, seal, sha256, sign, webNumber } from './crypto.ts';

const HOST = 'pc.docketrun.in';

/** vpc-root's side in Python, with the PC's own `lp` and `b64u`: what the app makes has to hold there, and the other way round. */
const PYTHON = `
import hashlib, hmac, json, os, sys
sys.path.insert(0, '../..')
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from vpc.common.protocol import lp, b64u, unb64u

m = json.load(sys.stdin)
host = m["host"]
point = lambda raw: ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
raw = lambda key: key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
pub = unb64u(m["pub"])
root = ec.derive_private_key(int(m["root"]), ec.SECP256R1())
if m["what"] == "root":
    print(json.dumps({"root_pub": b64u(raw(root.public_key()))}))
    sys.exit()

def signed(sig, data):
    r, s = (int.from_bytes(part, "big") for part in (sig[:32], sig[32:]))
    try:
        point(pub).verify(utils.encode_dss_signature(r, s), data, ec.ECDSA(hashes.SHA256()))
        return True
    except Exception:
        return False

key = lambda ikm, info: HKDF(hashes.SHA256(), 32, unb64u(m["sid"]), info).derive(ikm)
box = m["seal"]
ikm = root.exchange(ec.ECDH(), point(unb64u(box["epk"])))
plain = AESGCM(key(ikm, b"vpc1 seal")).decrypt(unb64u(box["iv"]), unb64u(box["ct"]), lp("vpc1 seal", host))
iv = os.urandom(12)
reply = AESGCM(key(ikm, b"vpc1 seal reply")).encrypt(iv, json.dumps({"bio": "next token"}).encode(), lp("vpc1 reply", host))
pair = lp("vpc1 web pair", host, pub, unb64u(m["nB"]), raw(root.public_key()), unb64u(m["nonceP"]))
number = int.from_bytes(hashlib.sha256(lp("vpc1 web number", pair)).digest()[:8], "big") % 10**8
print(json.dumps({
    "auth": signed(unb64u(m["authSig"]), lp("vpc1 auth", host, unb64u(m["nonce"]))),
    "act": signed(unb64u(m["actSig"]), lp("vpc1 act", host, hashlib.sha256(m["body"].encode()).digest())),
    "altered": signed(unb64u(m["actSig"]), lp("vpc1 act", host, hashlib.sha256((m["body"] + " ").encode()).digest())),
    "mac": hmac.compare_digest(hmac.new(unb64u(m["code"]), lp("vpc1 pair", host, pub), hashlib.sha256).digest(), unb64u(m["mac"])),
    "device": hashlib.sha256(pub).hexdigest()[:16], "number": f"{number:08d}", "plain": json.loads(plain),
    "reply": {"iv": b64u(iv), "ct": b64u(reply)}}))
`;
const python = (message: object) => JSON.parse(execFileSync('../.venv/bin/python', ['-B', '-c', PYTHON], { input: JSON.stringify(message), encoding: 'utf8' }));

test('pairing, number, signatures and seal hold against the PC\'s own code, and the app opens what the PC seals', async () => {
  const key = await makeDeviceKey();
  const base = { host: HOST, pub: b64u(key.pub), root: '1234567890123456789012345678901234567890' };
  const rootPub = unb64u(python({ ...base, what: 'root' }).root_pub);
  const [sid, nonce, code, nB, nonceP] = [random(16), random(32), random(16), random(32), random(32)];
  const body = JSON.stringify({ sid: b64u(sid), seq: 1, epoch: 'a1b2c3d4', act: 'files.write', args: { text: 'ä'.repeat(40_000) } });     // longer than a part of lp() may be; `epoch`: 6.2
  const pin = utf8('ab"\\ü 9');
  const sealed = await seal(rootPub, b64u(sid), HOST, 1766500000123, { pin, secret: { password: 'x"y' } });
  const answer = python({
    ...base, what: 'check', sid: b64u(sid), nonce: b64u(nonce), nB: b64u(nB), nonceP: b64u(nonceP), code: b64u(code), body, seal: sealed.seal,
    authSig: await sign(key, lp('vpc1 auth', HOST, nonce)), actSig: await sign(key, lp('vpc1 act', HOST, await sha256(utf8(body)))),
    mac: await hmac(code, lp('vpc1 pair', HOST, key.pub)),
  });
  expect(answer).toMatchObject({ auth: true, act: true, altered: false, mac: true, device: await deviceId(key.pub) });
  expect(answer.plain).toEqual({ n: 1766500000123, pin: 'ab"\\ü 9', secret: { password: 'x"y' } });
  expect((await webNumber(HOST, key.pub, nB, rootPub, nonceP)).replace(' ', '')).toBe(answer.number);
  expect(await sealed.open(answer.reply)).toEqual({ bio: 'next token' });
  expect([...pin].every((byte) => byte === 0)).toBe(true);        // the bytes that were handed over are gone
});

test('the device key cannot be read out', async () => {
  const { priv } = await makeDeviceKey();
  await expect(crypto.subtle.exportKey('pkcs8', priv)).rejects.toThrow();
});

test('a pairing code is taken as it is typed, pasted or read wrongly, and nothing else', () => {
  const bytes = Uint8Array.from({ length: 16 }, (_, i) => i * 9);
  const code = execFileSync('python3', ['-c', `import base64;print(base64.b32encode(bytes(i*9 for i in range(16))).decode().rstrip("="))`], { encoding: 'utf8' }).trim();
  expect(codeBytes(code)).toEqual(bytes);
  expect(codeBytes(groupCode(code).toLowerCase().replaceAll(' ', '-'))).toEqual(bytes);
  expect(cleanCode('0 1 8')).toBe('OIB');
  expect(codeBytes(code.slice(1))).toBeNull();
  expect(codeBytes(`${code.slice(0, 25)}7`)).toBeNull();          // the last letter carries two bits that have to be 0
});
