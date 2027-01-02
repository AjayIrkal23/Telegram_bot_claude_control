"""A device for the end-to-end run: what the app does in contracts 5 and 6, through the front and the door of one PC."""
import asyncio
import hashlib
import hmac
import json
import os
import socket
import ssl
import time
from base64 import b32decode

import aiohttp
from aiohttp.abc import AbstractResolver
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from vpc.common.protocol import b64u, lp, unb64u

RAW = serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
MERCY, GIRNI = "https://pc.docketrun.in", "https://pc-girni.docketrun.in"


class _Here(AbstractResolver):
    async def resolve(self, host, port=0, family=socket.AF_INET):
        return [{"hostname": host, "host": "127.0.0.1", "port": port, "family": family, "proto": 0, "flags": 0}]

    async def close(self):
        pass


class Device:
    def __init__(self, stack, pc: str = "mercy", tg: bool = True, origin: str = MERCY):
        self.stack, self.pc, self.tg, self.origin = stack, stack.pcs[pc], tg, origin
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.pub = self.key.public_key().public_bytes(*RAW)
        self.seq = self.number = self.sealed = 0
        self.seen: list[dict] = []
        self.epoch = self.rid = None    # of the unlock (contracts 6.2); of the last request (5.4)

    async def __aenter__(self) -> "Device":
        trust = ssl.create_default_context(cafile=str(self.stack.dir / "pc.pem"))
        self.http = aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=trust, resolver=_Here()))
        return self

    async def __aexit__(self, *_) -> None:
        await self.http.close()

    def url(self, path: str) -> str:
        return f"https://{self.pc.host}:{self.stack.port}{path}"

    def sign(self, message: bytes) -> str:
        r, s = decode_dss_signature(self.key.sign(message, ec.ECDSA(hashes.SHA256())))
        return b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))

    async def connect(self) -> None:
        self.ws = await self.http.ws_connect(self.url("/ws/rpc"), headers={"Origin": self.origin})
        self.hello = await self.wait("hello")

    async def wait(self, kind: str, number: int | None = None, seconds: float = 10) -> dict:
        async def look() -> dict:
            while True:
                for message in self.seen:
                    if message["t"] == kind and (number is None or message.get("id") == number):
                        self.seen.remove(message)
                        return message
                message = await self.ws.receive()
                if message.type != aiohttp.WSMsgType.TEXT:
                    raise ConnectionError(message.data)
                self.seen.append(json.loads(message.data))
        return await asyncio.wait_for(look(), seconds)

    async def ask(self, kind: str, **fields) -> dict:
        self.number += 1
        if kind in ("req", "root"):
            self.rid = fields.setdefault("rid", b64u(os.urandom(9)))
        await self.ws.send_json({"t": kind, "id": self.number, **fields})
        answer = await self.wait("res", self.number)
        if kind == "unlock" and answer.get("ok"):
            self.epoch = answer["data"].get("epoch")
        return answer

    async def answer(self, rid: str | None = None, age: float = 0) -> dict:
        """What became of a `req` or `root` whose answer was lost; without rid the last one."""
        return await self.ask("answer", rid=rid or self.rid, age=age)

    def _init_data(self) -> dict:
        return {"init_data": self.stack.telegram.init_data(time.time() + float(self.stack.clock.read_text()))} \
            if self.tg else {}

    async def pair(self, code: str) -> dict:
        secret, host = b32decode(code + "======"), self.pc.host
        mac = hmac.new(secret, lp("vpc1 pair", host, self.pub), hashlib.sha256).digest()
        await self.ws.send_json({"t": "pair", "pub": b64u(self.pub), "label": "Ajay's phone", "platform": "android",
                                 "mac": b64u(mac), **self._init_data()})
        paired = await self.wait("paired")
        self.root_pub = unb64u(paired["root_pub"])
        proof = hmac.new(secret, lp("vpc1 pair ok", host, self.pub, self.root_pub), hashlib.sha256).digest()
        assert paired["mac"] == b64u(proof)
        assert paired["device"] == hashlib.sha256(self.pub).hexdigest()[:16]
        return paired

    async def auth(self) -> dict:
        sig = self.sign(lp("vpc1 auth", self.pc.host, unb64u(self.hello["nonce"])))
        await self.ws.send_json({"t": "auth", "device": hashlib.sha256(self.pub).hexdigest()[:16], "sig": sig,
                                 "platform": "android", **self._init_data()})
        self.ready = await self.wait("ready")
        self.seq, self.epoch = 0, self.ready.get("epoch")
        return self.ready

    def seal(self, **plain) -> dict:
        self.sealed = max(self.sealed + 1, int(time.time() * 1000))
        own = ec.generate_private_key(ec.SECP256R1())
        shared = own.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), self.root_pub))
        key = HKDF(hashes.SHA256(), 32, unb64u(self.ready["sid"]), b"vpc1 seal").derive(shared)
        iv = os.urandom(12)
        text = json.dumps({"n": self.sealed, **plain}).encode()
        return {"epk": b64u(own.public_key().public_bytes(*RAW)), "iv": b64u(iv),
                "ct": b64u(AESGCM(key).encrypt(iv, text, lp("vpc1 seal", self.pc.host)))}

    async def signed(self, act: str, args: dict | None = None, **more) -> dict:
        self.seq += 1
        body = json.dumps({"sid": self.ready["sid"], "seq": self.seq, "epoch": self.epoch, "act": act,
                           "args": args or {}, **more})
        message = lp("vpc1 act", self.pc.host, hashlib.sha256(body.encode()).digest())
        return await self.ask("root", body=body, sig=self.sign(message))
