"""A text that only one browser can read (RFC 8291 with RFC 8188, one record), and the signature by which a push service
knows this PC again (RFC 8292). The same with python3-cryptography 3.4.8 (girni) and 46 (mercy)."""
import json
import os
import struct

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from vpc.common.protocol import b64u

from ..auth.keys import RootKey, public_key

BLOCK, RECORD = 512, 4096


def _hkdf(ikm: bytes, salt: bytes, info: bytes, size: int) -> bytes:
    return HKDF(hashes.SHA256(), size, salt, info).derive(ikm)


def encrypt(text: bytes, p256dh: bytes, auth: bytes, block: int = BLOCK, own=None, salt: bytes = b"") -> bytes:
    """The body of the request. Filled up to whole blocks, so that its length does not tell what it is about. `own` and
    `salt` are new for every message; only the example of the RFC gives them."""
    own, salt = own or ec.generate_private_key(ec.SECP256R1()), salt or os.urandom(16)
    ours = own.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    ikm = _hkdf(own.exchange(ec.ECDH(), public_key(p256dh)), auth, b"WebPush: info\0" + p256dh + ours, 32)
    key = _hkdf(ikm, salt, b"Content-Encoding: aes128gcm\0", 16)
    nonce = _hkdf(ikm, salt, b"Content-Encoding: nonce\0", 12)
    record = text + b"\x02"
    record += bytes(-len(record) % block)
    return salt + struct.pack(">IB", RECORD, len(ours)) + ours + AESGCM(key).encrypt(nonce, record, None)


class PushKey(RootKey):
    """/var/lib/vpc/push_key.pem: made, kept and set aside when broken like the root key, but it only signs. After a new
    one every page subscribes anew at its next unlock, because push.get then names another key."""

    def __init__(self, path):
        super().__init__(path, "")

    def token(self, audience: str, subject: str, expires: float) -> str:
        """The JWT for one push service."""
        parts = {"typ": "JWT", "alg": "ES256"}, {"aud": audience, "exp": int(expires), "sub": subject}
        text = ".".join(b64u(json.dumps(part, separators=(",", ":")).encode()) for part in parts)
        r, s = decode_dss_signature(self._key.sign(text.encode(), ec.ECDSA(hashes.SHA256())))
        return f"{text}.{b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"
