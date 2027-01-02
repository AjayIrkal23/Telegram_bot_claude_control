"""A made-up PC, its programs, a Telegram and a front on threads, for the tests of the setup. No tests in here."""
import asyncio
import datetime
import hashlib
import json
import os
import pwd
import socket
import ssl
import subprocess
import threading
import time
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from faketelegram import FakeTelegram, Refuse

from vpc.common.files import telegram as api
from vpc.common.protocol import b64u
from vpc.install import facts, reach, telegram

TOKEN = "4242:made-up-token-0123456789-abcdefgh"
ME = pwd.getpwuid(os.getuid())
HOME = ME.pw_dir
JOIN = "0f9a" * 16
UNTIL = int(time.time()) + 80000            # of invitation(): a true one ends within a day


class Programs:
    """`subprocess.run` of a PC: what each command says, by how its line begins."""

    def __init__(self, **more):
        self.says = {
            "gnome-shell": "GNOME Shell 42.9", "loginctl list-sessions": f"2 {ME.pw_uid} {ME.pw_name} seat0 tty2",
            "loginctl show-session": "Type=x11\nState=active\nClass=user", f"id -nG {ME.pw_name}": "adm sudo",
            "dpkg --print-architecture": "amd64", "/usr/bin/python3": "3.10", "timedatectl": "yes",
            "systemctl is-active NetworkManager": "active", "dpkg --audit": "",
            "ip -o route show default": "default via 192.168.1.1 dev eno1 proto dhcp",
            "shell": f"claude={HOME}/.local/bin/claude\ngh=/usr/bin/gh\ngit_name=Ajay\ngit_email=a@example.org",
        } | more
        self.asked: list[str] = []

    def __call__(self, argv, **_):
        line = "shell" if "-lc" in argv else " ".join(argv)
        self.asked.append(line)
        for start, out in self.says.items():
            if line.startswith(start) and out is not None:
                return subprocess.CompletedProcess(argv, 0, out, "")
        return subprocess.CompletedProcess(argv, 1, "", "")


def write(root: Path, path: str, text: str = "", mode: int = 0o644) -> Path:
    found = root / path.lstrip("/")
    found.parent.mkdir(parents=True, exist_ok=True)
    found.write_text(text)
    found.chmod(mode)
    return found


def made_pc(root: Path, release: str = "22.04", system: str = "Ubuntu 22.04.5 LTS", desktop: bool = True,
            ident: str = "ubuntu") -> Path:
    write(root, "etc/os-release", f'ID={ident}\nVERSION_ID="{release}"\nPRETTY_NAME="{system}"\n')
    write(root, "etc/hostname", "Girni_Desk\n")
    write(root, "etc/machine-id", "0123456789abcdef\n")
    write(root, "etc/passwd", f"root:x:0:0::/root:/bin/bash\n{ME.pw_name}:x:{ME.pw_uid}:{ME.pw_gid}::{HOME}:/bin/sh\n")
    (root / "run/systemd/system").mkdir(parents=True)
    (root / HOME.lstrip("/") / "Documents").mkdir(parents=True)
    write(root, "sys/class/net/eno1/type", "1\n")
    write(root, "sys/class/net/eno1/address", "aa:bb:cc:dd:ee:ff\n")
    if desktop:
        write(root, "usr/bin/gnome-shell")
    return root


def old_bot(root: Path, token: str = TOKEN) -> str:
    """The bot of before, as a system unit with its .env in a folder of his."""
    folder = f"{HOME}/CODE_FILES/bot"
    write(root, "etc/systemd/system/claude-rc-bot.service",
          f"[Service]\nWorkingDirectory={folder}\nEnvironmentFile={folder}/.env\n")
    write(root, f"{folder}/.env", f"TELEGRAM_BOT_TOKEN={token}\nALLOWED_USER_IDS=1,55\nPC_NAME=girni\n"
                                  f"PROJECTS_ROOT=~/CODE_FILES:~/Documents\n", 0o600)
    return folder


def looked(root: Path, programs: Programs | None = None) -> dict:
    return facts.facts(root, run=programs or Programs())


def a_pc(**more) -> dict:
    """facts() of an ordinary PC, for the tests that need no file system."""
    return {"ubuntu": "22.04", "arch": "amd64", "systemd": True, "desktop": "gnome", "user": ME.pw_name,
            "uid": ME.pw_uid, "home": HOME, "hostname": "Girni_Desk", "sudo": True, "installed": None, "bot": None,
            "bot_says": None, "others": {"users": [], "sessions": 0}, "kept": None, "answers": None, "folders": [],
            "pc_id": "abcd0123", "free_mb": 9000} | more


def invitation(**more) -> str:
    front = {"addr": "pc.example.org:443", "cert_sha256": "0" * 64}
    data = {"v": 1, "domain": "example.org", "front": front, "join": JOIN, "until": UNTIL,
            "code": b64u(b"c" * 16), "from": {"name": "girni", "host": "pc.example.org", "root_pub": "p" * 40,
                                              "shared": False, "bot_id": 4242},
            "names": ["girni", "mercy"], "bot": TOKEN, "login": {"host": "pc.example.org", "key": "k" * 40}} | more
    return "vpc1." + b64u(json.dumps({key: value for key, value in data.items() if value is not None}).encode())


def server_line(cert_sha256: str = "0" * 64, **more) -> str:
    data = {"v": 1, "domain": "example.org", "join": JOIN,
            "front": {"addr": "pc.example.org:443", "cert_sha256": cert_sha256}} | more
    return "vpc1." + b64u(json.dumps(data).encode())


class Telegram(FakeTelegram):
    """The fake Bot API with the two methods that the setup needs beside it, on a loop of its own."""

    def __init__(self):
        super().__init__()
        self.photos, self.people, self.loop = 0, {}, None

    async def answer(self, token, method, args, reader):
        if method in ("getchat", "getuserprofilephotos") and token not in self.revoked:
            self.asked.append((0.0, method, args))
            if method == "getuserprofilephotos":
                return {"total_count": self.photos, "photos": []}
            chat = int(args["chat_id"])
            if chat not in self.started:
                raise Refuse(400, "Bad Request: chat not found")
            return self.people.get(chat, {"id": chat, "first_name": "Ajay"})
        return await super().answer(token, method, args, reader)

    def tell(self, text: str, user: int = 1) -> None:
        done = threading.Event()
        self.loop.call_soon_threadsafe(lambda: (self.say(text, user), done.set()))
        done.wait(5)

    def methods(self) -> list[str]:
        return [method for _, method, _ in self.asked]


@pytest.fixture
def fake(monkeypatch):
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    found = Telegram()
    found.loop = loop
    asyncio.run_coroutine_threadsafe(found.__aenter__(), loop).result(5)
    monkeypatch.setattr(api, "API", found.url)
    monkeypatch.setattr(telegram, "AGAIN", 0)
    telegram._looked.clear()
    yield found
    asyncio.run_coroutine_threadsafe(found.__aexit__(), loop).result(5)
    loop.call_soon_threadsafe(loop.stop)
    thread.join(5)
    loop.close()


def closed_port() -> int:
    with socket.socket() as at:
        at.bind(("127.0.0.1", 0))
        return at.getsockname()[1]


class Front:
    """A front on 127.0.0.1: TLS 1.3 with a certificate of its own, one line in, one line out."""

    def __init__(self, folder: Path, answer: dict | None = None):
        self.answer, self.heard = answer if answer is not None else {"ok": True}, []
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "front")])
        now = datetime.datetime.now(datetime.timezone.utc)
        made = x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()) \
            .serial_number(1).not_valid_before(now - datetime.timedelta(days=1)) \
            .not_valid_after(now + datetime.timedelta(days=2)).sign(key, hashes.SHA256())
        der = made.public_bytes(serialization.Encoding.DER)
        self.sha256 = hashlib.sha256(der).hexdigest()
        cert = folder / "front.pem"
        cert.write_bytes(made.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(cert)
        self.context.set_alpn_protocols([reach.PROTOCOL])
        self.socket = socket.create_server(("127.0.0.1", 0))
        self.port = self.socket.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                plain, _ = self.socket.accept()
            except OSError:
                return
            try:
                with self.context.wrap_socket(plain, server_side=True) as secure:
                    secure.settimeout(5)
                    line = secure.makefile("rb").readline()
                    if line:
                        self.heard.append(json.loads(line))
                        secure.sendall((json.dumps(self.answer) + "\n").encode() if self.answer else b"")
            except (OSError, ValueError):
                pass

    def connect(self, address, timeout=None):
        return socket.create_connection(("127.0.0.1", self.port), timeout)

    def close(self) -> None:
        if self.socket.fileno() >= 0:
            self.socket.shutdown(socket.SHUT_RDWR)          # close() alone leaves a waiting accept() listening
            self.socket.close()
