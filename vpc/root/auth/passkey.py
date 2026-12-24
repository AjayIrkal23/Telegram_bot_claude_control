"""Passkeys (contracts 7): the checks of WebAuthn that count here, without a library, because the app sends the key
as SPKI and `attestation` is "none". ES256 and RS256 only."""
import hashlib
import hmac
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

from vpc.common.protocol import VpcError, b64u

from .keys import raw, strict_json

ES256, RS256 = -7, -257
_PRESENT, _VERIFIED, _HAS_KEY = 0x01, 0x04, 0x40


def _no(why: str) -> VpcError:
    return VpcError("refused", f"The passkey was not accepted: {why}.")


def rp_id(origin: str) -> str:
    return urlsplit(origin).hostname or ""


def _key(spki: bytes, alg: object):
    try:
        key = serialization.load_der_public_key(spki)
    except Exception:                   # whatever the parser thinks of a stranger's bytes
        raise _no("the key cannot be read") from None
    if alg == ES256 and isinstance(key, ec.EllipticCurvePublicKey) and key.curve.name == "secp256r1":
        return key
    if alg == RS256 and isinstance(key, rsa.RSAPublicKey) and 2048 <= key.key_size <= 8192:
        return key
    raise _no("its kind is not supported")


def _client(client_data: bytes, kind: str, challenge: bytes, origin: str) -> None:
    try:
        data = strict_json(client_data)
    except ValueError:
        raise _no("the browser's part cannot be read") from None
    if data.get("type") != kind:
        raise _no("it answers something else")
    if not isinstance(data.get("challenge"), str) \
            or not hmac.compare_digest(data["challenge"].encode("utf-8", "replace"), b64u(challenge).encode()):
        raise _no("it answers another question")
    if data.get("origin") != origin or data.get("crossOrigin", False) is not False or "topOrigin" in data:
        raise _no("it comes from another page")


def _authenticator(auth_data: bytes, origin: str) -> int:
    """The signature counter, after the hash of the page's host and the flags."""
    if len(auth_data) < 37:
        raise _no("it is cut")
    if not hmac.compare_digest(auth_data[:32], hashlib.sha256(rp_id(origin).encode()).digest()):
        raise _no("it is for another page")
    if not auth_data[32] & _PRESENT or not auth_data[32] & _VERIFIED:
        raise _no("nobody showed finger, face or screen lock")
    return int.from_bytes(auth_data[33:37], "big")


def register(given: dict, challenge: bytes, origin: str) -> tuple[str, dict]:
    """(id, entry) of a new passkey. given: cred_id, spki, client_data, auth_data (b64u) and alg."""
    cred, spki = raw(given["cred_id"], name="cred_id"), raw(given["spki"], name="spki")
    auth_data = raw(given["auth_data"], name="auth_data")
    _client(raw(given["client_data"], name="client_data"), "webauthn.create", challenge, origin)
    count = _authenticator(auth_data, origin)
    size = int.from_bytes(auth_data[53:55], "big")
    if not auth_data[32] & _HAS_KEY or not 16 <= size <= 1023 or auth_data[55:55 + size] != cred:
        raise _no("its id does not fit")
    _key(spki, given["alg"])
    return b64u(cred), {"spki": b64u(spki), "alg": given["alg"], "rp": rp_id(origin), "count": count}


def prove(answer: object, known: dict, challenge: bytes, origin: str) -> tuple[str, int]:
    """(id, new counter) of the passkey that signed. known: id -> entry, only those of this page."""
    if not isinstance(answer, dict) or set(answer) != {"id", "client_data", "auth_data", "signature"}:
        raise VpcError("bad_args", "The passkey's answer is not whole.")
    cred = b64u(raw(answer["id"], name="id"))
    entry = known.get(cred)
    if not entry:
        raise _no("this PC does not know it")
    client_data, auth_data = raw(answer["client_data"], name="client_data"), raw(answer["auth_data"], name="auth_data")
    signature = raw(answer["signature"], name="signature")
    _client(client_data, "webauthn.get", challenge, origin)
    count = _authenticator(auth_data, origin)
    message = auth_data + hashlib.sha256(client_data).digest()
    key = _key(raw(entry["spki"]), entry["alg"])
    try:
        if entry["alg"] == ES256:
            key.verify(signature, message, ec.ECDSA(hashes.SHA256()))
        else:
            key.verify(signature, message, padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature:
        raise _no("the signature is wrong") from None
    if (count or entry["count"]) and count <= entry["count"]:
        raise _no("a copy of it was used before")
    return cred, count
