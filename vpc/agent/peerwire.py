"""The words of the peer link (contracts 27.4) without a socket: who calls whom, the pauses, the two hellos, and
numbered messages with a mac, so that neither the server in between nor a forged certificate can say anything."""
import hashlib
import hmac
import json

from ..common.protocol import b64u, lp, unb64u

VERSION = 1
FIRST_MOST = 8 * 1024                   # what a stranger may say
MOST = 32 * 1024                        # of `b`
PING, SILENT, FIRST = 10, 25, 10        # seconds
PAUSE, PAUSE_MOST = 5, 300


def calls(me: str, peer: str) -> bool:
    """Whether this PC is the one that dials: never both sides, never neither."""
    return peer.encode() > me.encode()


def pause(last: float) -> float:
    return min(last * 2, PAUSE_MOST) if last else PAUSE


def read(text, most: int) -> dict:
    """ValueError for all that is no small JSON object."""
    if not isinstance(text, str) or len(text.encode("utf-8", "surrogatepass")) > most:
        raise ValueError("too long, or no text")
    try:
        data = json.loads(text)
    except RecursionError:
        raise ValueError("nested too deep") from None
    if not isinstance(data, dict):
        raise ValueError("no object")
    return data


def hello(host: str, nonce: str) -> str:
    return json.dumps({"t": "peer", "v": VERSION, "host": host, "nonce": nonce}, separators=(",", ":"))


def read_hello(data: dict) -> dict:
    nonce = data.get("nonce")
    if data.get("t") != "peer" or type(data.get("v")) is not int or not isinstance(data.get("host"), str) \
            or not isinstance(nonce, str) or len(nonce) != 43:
        raise ValueError("no hello")
    return data


class Wire:
    """The two directions of one link, each with its key and its count. keys: {"out", "in"} of op `peer_key`."""

    def __init__(self, keys: dict):
        self._out, self._in = unb64u(keys["out"]), unb64u(keys["in"])
        self.sent = self.got = 0

    @staticmethod
    def _mac(key: bytes, number: int, text: str) -> str:
        return b64u(hmac.new(key, lp("vpc1 peer msg", number.to_bytes(8, "big"), text), hashlib.sha256).digest())

    def seal(self, body: dict) -> str:
        text = json.dumps({**body, "v": VERSION}, separators=(",", ":"))
        if len(text.encode()) > MOST:
            raise ValueError("too long for the link")
        self.sent += 1
        return json.dumps({"n": self.sent, "b": text, "mac": self._mac(self._out, self.sent, text)},
                          separators=(",", ":"))

    def open(self, message: str, most: int = 2 * MOST + 200) -> dict:
        """`b` of the next message. ValueError for a repeated or missing number and for a changed byte."""
        outer = read(message, most)
        number, text, mac = outer.get("n"), outer.get("b"), outer.get("mac")
        if type(number) is not int or number != self.got + 1 or not isinstance(text, str) or len(text) > MOST \
                or not isinstance(mac, str) or not hmac.compare_digest(mac.encode(),
                                                                       self._mac(self._in, number, text).encode()):
            raise ValueError("not the next message of the other side")
        body = read(text, MOST)
        if body.get("v") != VERSION:
            raise ValueError("another version inside")
        self.got = number
        return body
