"""A push service of the tests, on 127.0.0.1: it makes the subscriptions that a browser would have, takes what vpc-root
sends, opens it with the browser's keys and checks the signature as the real ones do. Nothing goes to Google or Apple.

    with PushService() as service:                  # settings of vpc-root: "push_api": service.url
        sub = service.subscribe(key)                # {"endpoint", "p256dh", "auth"} for `secret` of push.set
        service.answer(500, after=30)               # the next answers; afterwards 201 again
        service.kept                                # [{"endpoint", "headers", "claims", "text", "size", "at"}, …]

For Playwright (tests.md 2): `python service.py` prints {"url": …} and ends when its stdin closes. Over HTTP:
    POST /new    {"key": "<applicationServerKey, b64u>"}         -> what PushSubscription.toJSON() gives
    POST /next   {"statuses": [410], "after": 30, "seconds": 0}  -> what the next requests are answered
    GET  /kept                                                   -> the list; its `text` is what a service worker gets
"""

import json
import os
import struct
import sys
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, hmac
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

CURVE = ec.SECP256R1()


def b64u(data: bytes) -> str:
    return urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64u(text: str) -> bytes:
    return urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mac(key: bytes, data: bytes) -> bytes:
    made = hmac.HMAC(key, hashes.SHA256())
    made.update(data)
    return made.finalize()


def _derive(salt: bytes, ikm: bytes, info: bytes, size: int) -> bytes:
    """HKDF by hand, as RFC 8291 writes it: this side shares no line with vpc/root/push/crypto.py."""
    return _mac(_mac(salt, ikm), info + b"\x01")[:size]


def decrypt(body: bytes, key: ec.EllipticCurvePrivateKey, auth: bytes) -> tuple[bytes, int]:
    """The browser's side of RFC 8291: (the text, the size of the padded record)."""
    salt, (_, size) = body[:16], struct.unpack(">IB", body[16:21])
    theirs, record = body[21 : 21 + size], body[21 + size :]
    ours = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    shared = key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(CURVE, theirs))
    ikm = _derive(auth, shared, b"WebPush: info\0" + ours + theirs, 32)
    plain = AESGCM(_derive(salt, ikm, b"Content-Encoding: aes128gcm\0", 16)).decrypt(
        _derive(salt, ikm, b"Content-Encoding: nonce\0", 12), record, None
    )
    text = plain.rstrip(b"\0")
    assert text.endswith(b"\x02"), "the last record ends with 2"
    return text[:-1], len(plain)


def claims(header: str) -> tuple[dict, str]:
    """`Authorization: vapid t=…, k=…` -> (what the JWT says, k). InvalidSignature when k did not sign it."""
    fields = dict(part.strip().split("=", 1) for part in header.removeprefix("vapid ").split(","))
    text, _, sig = fields["t"].rpartition(".")
    raw = unb64u(sig)
    der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    ec.EllipticCurvePublicKey.from_encoded_point(CURVE, unb64u(fields["k"])).verify(
        der, text.encode(), ec.ECDSA(hashes.SHA256())
    )
    assert json.loads(unb64u(text.split(".")[0])) == {"typ": "JWT", "alg": "ES256"} and len(raw) == 64
    return json.loads(unb64u(text.split(".")[1])), fields["k"]


class PushService:
    def __init__(self):
        self.kept: list[dict] = []
        self.seen: list[int] = []  # the status of every answer
        self._browsers: dict[str, tuple] = {}  # path -> (private key, auth, applicationServerKey)
        self._next: list[tuple[int, int, float]] = []
        self._lock = Lock()
        service = self

        class Handler(BaseHTTPRequestHandler):
            def _give(self, status: int, data=None, **headers) -> None:
                body = b"" if data is None else json.dumps(data).encode()
                self.send_response(status)
                for name, value in {"Content-Length": str(len(body)), **headers}.items():
                    self.send_header(name.replace("_", "-"), value)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self._give(200, service.kept) if self.path == "/kept" else self._give(404)

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if self.path == "/new":
                    sub = service.subscribe(json.loads(body)["key"])
                    self._give(
                        200,
                        {
                            "endpoint": sub["endpoint"],
                            "expirationTime": None,
                            "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]},
                        },
                    )
                elif self.path == "/next":
                    given = json.loads(body)
                    service.answer(*given["statuses"], after=given.get("after", 0), seconds=given.get("seconds", 0))
                    self._give(200)
                else:
                    status, after = service.take(self.path, dict(self.headers), body)
                    more = {"Retry_After": str(after)} if after else {}
                    if status == 302:
                        more["Location"] = f"{service.url}/kept"
                    self._give(status, {"reason": "BadJwtToken"} if status == 403 else None, **more)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def __enter__(self) -> "PushService":
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def subscribe(self, key: str) -> dict:
        """What a browser would have after pushManager.subscribe({applicationServerKey: key})."""
        own, auth = ec.generate_private_key(CURVE), os.urandom(16)
        path = f"/send/{b64u(os.urandom(24))}"
        self._browsers[path] = own, auth, key
        point = own.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        return {"endpoint": self.url + path, "p256dh": b64u(point), "auth": b64u(auth)}

    def answer(self, *statuses: int, after: int = 0, seconds: float = 0) -> None:
        """What the next requests get, one each. seconds: so long it thinks first."""
        self._next = [(status, after, seconds) for status in statuses]

    def take(self, path: str, headers: dict, body: bytes) -> tuple[int, int]:
        with self._lock:
            status, after, seconds = self._next.pop(0) if self._next else (201, 0, 0)
        time.sleep(seconds)
        found = self._browsers.get(path)
        if not found:
            status = 404
        else:
            own, auth, key = found
            try:
                said, k = claims(headers["Authorization"])
                text, size = decrypt(body, own, auth)
                if k != key or said["aud"] != self.url:  # as the real ones: another key than that of the subscription
                    status = 403
            except (InvalidSignature, KeyError, ValueError, AssertionError):
                status = 400
            if status in (200, 201, 202):
                self.kept.append(
                    {
                        "endpoint": self.url + path,
                        "headers": headers,
                        "claims": said,
                        "size": size,
                        "text": text.decode(),
                        "at": time.time(),
                    }
                )
        self.seen.append(status)
        return status, after

    def shown(self) -> list[dict]:
        """The notifications of what was kept."""
        return [json.loads(one["text"])["notification"] for one in self.kept]


if __name__ == "__main__":
    with PushService() as running:
        print(json.dumps({"url": running.url}), flush=True)
        sys.stdin.read()
