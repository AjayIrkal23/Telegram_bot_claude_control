"""His phone, for the machines (contracts 30.6): `Device(s, host)` is the browser door's device of the end-to-end run
(vpc/tests/e2e/client.py), trusting Pebble and coming in through the stand-in front. A real vpc-root takes only
Telegram's own key, so it comes in with a code (or a number), never with init_data."""
import json
import os
import shutil
import time
from pathlib import Path
from types import SimpleNamespace

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from vpc.common import registry
from vpc.common.protocol import b64u, lp, unb64u
from vpc.tests.e2e import client


class Refused(Exception):
    def __init__(self, answer: dict):
        super().__init__(f"{answer.get('code')}: {answer.get('msg')}")
        self.answer, self.code = answer, answer.get("code")


class Device(client.Device):
    def __init__(self, s, host: str, origin: str | None = None, trust: Path | None = None):
        """`trust`: the authority of the PC's certificate; without it Pebble's of this run."""
        folder = s.out / "device"
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(trust or s.acme.root, folder / "pc.pem")
        here = SimpleNamespace(pcs={host: SimpleNamespace(host=host)}, dir=folder, port=s.front.port,
                               telegram=None, clock=None)
        super().__init__(here, host, tg=False, origin=origin or f"https://{host}")
        self.ws = None
        self.epoch = None          # of the unlock: a signed body counts only for this stretch of it

    async def __aexit__(self, *error) -> None:
        if self.ws:
            await self.ws.close()
        await super().__aexit__(*error)

    async def pair(self, code: str) -> dict:
        """With a code of `vpc pair`; afterwards it is signed in."""
        if not self.ws or self.ws.closed:
            await self.connect()
        await super().pair(code)
        return await self.auth()

    @staticmethod
    def _data(answer: dict):
        if not answer.get("ok"):
            raise Refused(answer)
        return answer.get("data")

    async def unlock(self, pin: str) -> dict:
        data = self._data(await self.ask("unlock", seal=self.seal(pin=pin)))
        self.epoch = data.get("epoch")
        return data

    async def secret(self, id: str, args: dict, pin: str) -> dict:
        """An action whose answer is secret, such as an invitation: vpc-root seals the answer to the key of this very
        seal, so the seal is made here and its key kept to open it (contracts 6)."""
        own = ec.generate_private_key(ec.SECP256R1())
        ikm = own.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), self.root_pub))
        sid, host = unb64u(self.ready["sid"]), self.pc.host

        def key(info: bytes) -> AESGCM:
            return AESGCM(HKDF(hashes.SHA256(), 32, sid, info).derive(ikm))
        self.sealed = max(self.sealed + 1, int(time.time() * 1000))
        iv, text = os.urandom(12), json.dumps({"n": self.sealed, "pin": pin}).encode()
        seal = {"epk": b64u(own.public_key().public_bytes(*client.RAW)), "iv": b64u(iv),
                "ct": b64u(key(b"vpc1 seal").encrypt(iv, text, lp("vpc1 seal", host)))}
        box = self._data(await self.signed(id, args, seal=seal))["reply"]
        return json.loads(key(b"vpc1 seal reply").decrypt(unb64u(box["iv"]), unb64u(box["ct"]), lp("vpc1 reply", host)))

    async def act(self, id: str, args: dict | None = None, pin: str | None = None):
        """What a press on the page sends: signed when vpc-root does it, else a plain request. Refused says why."""
        more = ({"epoch": self.epoch} if self.epoch else {}) | ({"seal": self.seal(pin=pin)} if pin else {})
        if registry.load()[id]["by"] == "R":
            return self._data(await self.signed(id, args, **more))
        answer = await self.ask("req", act=id, args=args or {})
        if answer.get("code") == "need_signed":
            answer = await self.signed(id, args, **more)
        return self._data(answer)

    async def topic(self, name: str, args: dict | None = None):
        """The first data of a topic."""
        self._data(await self.ask("sub", topic=name, args=args or {}))
        number = self.number
        data = (await self.wait("ev", number, seconds=20))["data"]
        await self.ws.send_json({"t": "unsub", "id": number})
        return data
