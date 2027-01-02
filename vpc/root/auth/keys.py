"""The keys of contracts 5.1 and 6.1: device signatures (ECDSA P-256 as WebCrypto writes them) and what is sealed to
this PC's root key. Works with python3-cryptography 3.4.8 (girni) and 46 (mercy)."""
import hashlib
import json
import os
from pathlib import Path

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from vpc.common.protocol import VpcError, b64u, lp, unb64u

from .. import store

_CURVE = ec.SECP256R1()
_X962 = (serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
SEAL_KEYS = {"n", "pin", "bio", "passkey", "new_pin", "secret"}


def raw(text: object, size: int | None = None, name: str = "value") -> bytes:
    """The bytes of a b64u text, of exactly `size` when given."""
    try:
        data = unb64u(text)
    except ValueError:
        data = None
    if data is None or (size is not None and len(data) != size):
        raise VpcError("bad_args", f"{name}: not as it has to be.")
    return data


def strict_json(text: str | bytes) -> dict:
    """An object in which no name stands twice and no number is NaN. ValueError otherwise."""
    def pairs(items):
        found = dict(items)
        if len(found) != len(items):
            raise ValueError("a name stands twice")
        return found

    def constant(name):
        raise ValueError(name)
    try:
        data = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except RecursionError:
        raise ValueError("too deep") from None
    if not isinstance(data, dict):
        raise ValueError("not an object")
    return data


def public_key(point: bytes) -> ec.EllipticCurvePublicKey:
    """65 bytes from a browser; a point that is not on the curve is refused."""
    if len(point) != 65 or point[0] != 4:
        raise VpcError("bad_args", "That is no P-256 key.")
    try:
        return ec.EllipticCurvePublicKey.from_encoded_point(_CURVE, point)
    except ValueError:
        raise VpcError("bad_args", "That is no P-256 key.") from None


def device_id(point: bytes) -> str:
    return hashlib.sha256(point).hexdigest()[:16]


def signed(point: bytes, sig: object, message: bytes) -> bool:
    """Whether sig (raw r||s, b64u) is this device's signature of message."""
    try:
        given = unb64u(sig)
        if len(given) != 64:
            return False
        der = encode_dss_signature(int.from_bytes(given[:32], "big"), int.from_bytes(given[32:], "big"))
        public_key(point).verify(der, message, ec.ECDSA(hashes.SHA256()))
        return True
    except (ValueError, InvalidSignature, VpcError):
        return False


class Seal:
    """An opened seal: what stood in it, and the way to answer in secret."""

    def __init__(self, data: dict, reply_key: bytes, host: str):
        self.data, self._key, self._host = data, reply_key, host

    def reply(self, answer: dict) -> dict:
        iv = os.urandom(12)
        text = json.dumps(answer, separators=(",", ":")).encode()
        return {"iv": b64u(iv), "ct": b64u(AESGCM(self._key).encrypt(iv, text, lp("vpc1 reply", self._host)))}


class RootKey:
    """This PC's static ECDH key; its public half is pinned by every device."""

    def __init__(self, path: Path, host: str):
        self.host, self.fresh = host, False
        try:
            data = path.read_bytes() if not path.is_symlink() else b""
            self._key = serialization.load_pem_private_key(data, None)
            if not isinstance(self._key, ec.EllipticCurvePrivateKey) or self._key.curve.name != "secp256r1":
                raise ValueError("not a P-256 key")
        except (OSError, ValueError, TypeError):
            if path.exists():
                store.Store.set_aside(path)
            self._key, self.fresh = ec.generate_private_key(_CURVE), True
            store.write(path, self._key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                      serialization.NoEncryption()))
        self.public = self._key.public_key().public_bytes(*_X962)

    def exchange(self, point: bytes) -> bytes:
        """ECDH with the root key of another PC, for the peer link and a move. The private half stays here."""
        return self._key.exchange(ec.ECDH(), public_key(point))

    def open(self, seal: object, sid: bytes) -> Seal:
        """Raises bad_args for whatever is not a whole seal for this PC and this session."""
        ikm = self._exchange(seal)
        data = self._decrypt(seal, self._hkdf(ikm, sid, b"vpc1 seal"), lp("vpc1 seal", self.host))
        if set(data) - SEAL_KEYS or type(data.get("n")) is not int or not 0 < data["n"] < 2**53 \
                or len({"pin", "bio", "passkey"} & set(data)) > 1 or not isinstance(data.get("secret", {}), dict) \
                or not all(isinstance(data.get(name, ""), str) for name in ("pin", "bio", "new_pin")):
            raise VpcError("bad_args", "The seal does not hold what it should.")
        return Seal(data, self._hkdf(ikm, sid, b"vpc1 seal reply"), self.host)

    def open_login(self, seal: object, nonce: bytes, pub: bytes) -> dict:
        """The name and password of a `login` (25.2): bound to this socket's nonce and to this browser's key."""
        key = self._hkdf(self._exchange(seal), nonce, b"vpc1 login")
        data = self._decrypt(seal, key, lp("vpc1 login", self.host, pub))
        if set(data) != {"user", "password"} or not all(isinstance(value, str) for value in data.values()):
            raise VpcError("bad_args", "The seal does not hold what it should.")
        return data

    def _exchange(self, seal: object) -> bytes:
        if not isinstance(seal, dict) or set(seal) != {"epk", "iv", "ct"}:
            raise VpcError("bad_args", "The seal is not whole.")
        return self._key.exchange(ec.ECDH(), public_key(raw(seal["epk"], 65, "epk")))

    @staticmethod
    def _decrypt(seal: dict, key: bytes, aad: bytes) -> dict:
        try:
            return strict_json(AESGCM(key).decrypt(raw(seal["iv"], 12, "iv"), raw(seal["ct"], name="ct"), aad))
        except (InvalidTag, ValueError):
            raise VpcError("bad_args", "The seal does not open.") from None

    @staticmethod
    def _hkdf(ikm: bytes, salt: bytes, info: bytes) -> bytes:
        return HKDF(hashes.SHA256(), 32, salt, info).derive(ikm)
