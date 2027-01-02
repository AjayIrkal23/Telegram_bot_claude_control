"""The other side of vpc-root in the tests: a browser (WebCrypto in Node), a Bot API, a paired device."""

import json
import shutil
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vpc.common.protocol import b64u

HOSTS = {"mercy": "pc.docketrun.in", "girni": "pc-girni.docketrun.in"}


OWNER, BOT = 4711, 99


TOKEN = f"{BOT}:TEST-token_which-is-secret"


PIN = "482913"


class Browser:
    """fixtures/browser.mjs: signs, seals and opens as the app does. appcrypto.mjs does it with the app's own code."""

    def __init__(self, script: str = "browser.mjs"):
        self.child = subprocess.Popen(
            [shutil.which("node"), str(Path(__file__).with_name(script))],
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )

    def __call__(self, call: str, **given):
        self.child.stdin.write(json.dumps({"call": call, **given}) + "\n")
        self.child.stdin.flush()
        answer = json.loads(self.child.stdout.readline())
        assert "ok" in answer, answer
        return answer["ok"]

    def close(self) -> None:
        self.child.stdin.close()
        self.child.stdout.close()
        self.child.wait(5)


class Telegram:
    """A Bot API that writes down what it gets, and signs init_data as Telegram would."""

    def __init__(self):
        self.calls: list[tuple[str, dict]] = []
        self.fail: list[int] = []  # statuses to answer first
        self.key = Ed25519PrivateKey.generate()
        lab = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                status = lab.fail.pop(0) if lab.fail else 200
                if status == 200:
                    lab.calls.append((self.path.rsplit("/", 1)[1], body))
                answer = json.dumps({"ok": status == 200, "result": {"message_id": len(lab.calls)}}).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    @property
    def public(self) -> str:
        return self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()

    def init_data(self, when: float, user: int = OWNER, bot: int = BOT) -> str:
        fields = {
            "auth_date": str(int(when)),
            "query_id": "AAx",
            "user": json.dumps({"id": user, "first_name": "A & B"}),
        }
        text = f"{bot}:WebAppData\n" + "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
        return urlencode({**fields, "hash": "0" * 64, "signature": b64u(self.key.sign(text.encode()))})

    def texts(self, method: str = "sendMessage") -> list[str]:
        return [body["text"] for name, body in self.calls if name == method]

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class Phone:
    """One device: its key lives in the Browser process."""

    def __init__(self, lab, name: str, tg: bool, platform: str, page: str):
        self.lab, self.name, self.tg, self.platform = lab, name, tg, platform
        self.origin = f"https://{HOSTS[page]}"
        self.device, self.sid, self.seq, self.number = "", "", 0, 1_766_000_000_000
        self.addr, self.epoch = "203.0.113.7", ""

    def _who(self, **more) -> dict:
        if self.tg:
            more["init_data"] = self.lab.telegram.init_data(self.lab.core.clock.wall())
        return {**more, "addr": self.addr, "origin": self.origin}

    async def pair(self, label: str = "", code: str | None = None) -> dict:
        lab, host = self.lab, self.lab.host
        code = code or (await lab.admin("pair"))["code"]
        nonce = (await lab.op("nonce"))["nonce"]
        answer = await lab.op(
            "pair",
            nonce=nonce,
            pub=lab.browser("pub", name=self.name),
            label=label or self.name,
            platform=self.platform,
            mac=lab.browser("pair_mac", name=self.name, host=host, secret=code),
            **self._who(),
        )
        assert answer["mac"] == lab.browser(
            "pair_ok", name=self.name, host=host, secret=code, root_pub=answer["root_pub"]
        )
        self.device = answer["device"]
        return answer

    async def auth(self, nonce: str | None = None, **more) -> dict:
        nonce = nonce or (await self.lab.op("nonce"))["nonce"]
        given = {
            "nonce": nonce,
            "device": self.device or self.lab.browser("device", name=self.name),
            "sig": self.lab.browser("auth", name=self.name, host=self.lab.host, nonce=nonce),
            "platform": self.platform,
            **self._who(),
        }
        answer = await self.lab.op("auth", **{**given, **more})
        self.sid, self.seq, self.device = answer["sid"], 0, answer["device"]["id"]
        self.epoch = answer["epoch"]
        return answer

    def seal(self, **plain) -> dict:
        self.number += 1
        return self.lab.browser(
            "seal",
            root_pub=b64u(self.lab.core.key.public),
            sid=self.sid,
            host=self.lab.host,
            plain={"n": self.number, **plain},
        )

    async def unlock(self, **proof) -> dict:
        proof = proof or {"pin": PIN}
        self.sealed = self.seal(**proof)
        answer = await self.lab.op("unlock", sid=self.sid, seal=self.sealed)
        self.epoch = answer.get("epoch", self.epoch)
        return answer

    def signed(self, act: str, args: dict | None = None, seal: dict | None = None, **more) -> dict:
        """The fields of the op `act`, signed. more: other values in the body."""
        self.seq += 1
        body = {
            "sid": self.sid,
            "seq": self.seq,
            "epoch": self.epoch,
            "act": act,
            "args": args or {},
            **({"seal": seal} if seal else {}),
            **more,
        }
        text = json.dumps(body)
        return {
            "sid": self.sid,
            "body": text,
            "opened_at": self.lab.core.clock.wall(),
            "sig": self.lab.browser("act", name=self.name, host=self.lab.host, body=text),
        }

    async def act(self, act: str, args: dict | None = None, seal: dict | None = None, **more) -> dict:
        self.sealed = seal
        return await self.lab.op("act", **self.signed(act, args, seal, **more))

    def reply(self, reply: dict) -> dict:
        """Opens what came back for the last seal."""
        return self.lab.browser("open_reply", epk=self.sealed["epk"], reply=reply)
