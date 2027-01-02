"""vpc/server/keys.py (install.md 2): the server's files, what is kept, what is refused, that no secret reaches the screen, and that the
real front takes what it writes."""
import base64
import hashlib
import importlib.util
import json
import os
import shutil
import socket
import stat
import subprocess
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import serialization

from vpc.install import line, reach

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("server_keys", ROOT / "vpc/server/keys.py")
keys = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(keys)

GIRNI, MERCY = "pc-girni.docketrun.in", "pc.docketrun.in"
LABELS = """traefik.enable=true
traefik.tcp.routers.vpc.entrypoints=https
traefik.tcp.routers.vpc.rule=HostSNIRegexp(`^pc(-[a-z0-9]{1,32})?[.]docketrun[.]in\\z`)
traefik.tcp.routers.vpc.tls.passthrough=true
traefik.tcp.routers.vpc.service=vpc
traefik.tcp.services.vpc.loadbalancer.server.port=8443
traefik.tcp.services.vpc.loadbalancer.proxyprotocol.version=1
"""


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def env(folder: Path) -> dict:
    return keys.read_env(folder / "server.env")


def files(folder: Path) -> dict:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def call(folder: Path, *args: str) -> tuple[int, str]:
    out = subprocess.run([str(ROOT / "vpc/.venv/bin/python") if (ROOT / "vpc/.venv").exists() else "python3", str(ROOT / "vpc/server/keys.py"),
                          "--dir", str(folder), *args], capture_output=True, text=True, timeout=60, check=False)
    return out.returncode, out.stdout + out.stderr


def secrets_of(folder: Path) -> list[str]:
    found = [pc["key"] for pc in json.loads((folder / "keys.json").read_text()).values() if "key" in pc]
    return found + (folder / "join").read_text().split() + [env(folder)["LINK_KEY"], (folder / "line").read_text().strip()[:40]]


def test_a_new_server(tmp_path):
    folder = tmp_path / "vpc front"                 # a path with a space
    code, out = call(folder, "--init", "--pc", GIRNI)
    assert code == 0, out
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert {name: stat.S_IMODE((folder / name).stat().st_mode) for name in files(folder)} == dict.fromkeys(
        ["link.crt", "link.key", "join", "keys.json", "server.env", "labels.txt", "line", f"line-{GIRNI}"], 0o600)
    assert not [secret for secret in secrets_of(folder) if secret in out] and "needs your word" in out
    key = json.loads((folder / "keys.json").read_text())[GIRNI]["key"]
    join = (folder / "join").read_text().split()
    values = env(folder)
    assert values["PC_KEYS"] == f"{GIRNI}={sha(key)}" and values["JOIN_KEYS"] == sha(join[0]) and len(join) == 1
    assert (values["DOMAIN"], values["NEED_PROXY"], values["BLOCKED_HOSTS"]) == ("docketrun.in", "1", "")
    assert all("\n" not in value for value in values.values())
    assert (folder / "labels.txt").read_text() == LABELS
    cert = x509.load_pem_x509_certificate((folder / "link.crt").read_bytes())
    assert cert.subject.rfc4514_string() == "CN=vpc-link" and cert.public_key().curve.name == "secp256r1"
    assert (cert.not_valid_after - cert.not_valid_before).days >= 3650
    assert base64.b64decode(values["LINK_CERT"]) == (folder / "link.crt").read_bytes()
    pinned = hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()
    for name, pc in (("line", None), (f"line-{GIRNI}", {"host": GIRNI, "key": key})):
        read = line.read((folder / name).read_text())
        assert read["kind"] == "server" and read.get("pc") == pc and read["join"] == join[0]
        assert read["front"] == {"addr": "pc.docketrun.in:443", "cert_sha256": pinned}
    before = files(folder)
    code, out = call(folder)                        # a second run changes nothing
    assert code == 0 and "Nothing changed" in out and files(folder) == before
    code, out = call(folder, "--init")
    assert code == 0 and files(folder) == before


def test_without_init_there_is_no_second_server(tmp_path):
    folder = tmp_path / "none"
    for args in ((), ("--pc-hash", f"{MERCY}={sha('x')}"), ("--new-join",)):
        code, out = call(folder, *args)
        assert code == 1 and "This folder has no server" in out and not folder.exists()


def test_what_stands_there_is_kept(tmp_path):
    """The form of 24 December: a key, the certificate, and a server.env without the joining."""
    folder = tmp_path / "old"
    assert keys.main(["--dir", str(folder), "--init", "--pc", GIRNI]) == 0
    for name in ("join", "line", "labels.txt", f"line-{GIRNI}"):
        (folder / name).unlink()
    old = {name: value for name, value in env(folder).items() if name in ("PC_KEYS", "LINK_CERT", "LINK_KEY")} | {"HEALTH_LISTEN": "127.0.0.1:8080"}
    (folder / "server.env").write_text("".join(f"{name}={value}\n" for name, value in old.items()))
    kept = {name: (folder / name).read_bytes() for name in ("link.crt", "link.key", "keys.json")}
    assert keys.main(["--dir", str(folder)]) == 0
    assert {name: (folder / name).read_bytes() for name in kept} == kept
    now = env(folder)
    assert {name: now[name] for name in old} == old and now["NEED_PROXY"] == "1" and len(now["JOIN_KEYS"]) == 64
    assert (folder / "line").exists() and (folder / f"line-{GIRNI}").exists()


def test_without_the_join_file_the_secret_of_the_server_is_not_replaced(tmp_path):
    """Every joined PC holds it: a new one here would lock them all out at the next deploy."""
    folder = tmp_path / "s"
    assert keys.main(["--dir", str(folder), "--init", "--pc", GIRNI]) == 0
    (folder / "join").unlink()
    before = files(folder)
    for args in ((), ("--new-join",)):
        code, out = call(folder, *args)
        assert code == 1 and files(folder) == before and "join" in out, out


def test_names_given_by_hand_and_blocks(tmp_path):
    folder = tmp_path / "s"
    assert keys.main(["--dir", str(folder), "--init", "--pc", GIRNI]) == 0
    hashed = sha("the key of mercy")
    assert keys.main(["--dir", str(folder), "--pc-hash", f"{MERCY}={hashed.upper()}", "--block", "pc-lost.docketrun.in"]) == 0
    assert line.read((folder / f"line-{MERCY}").read_text())["pc"] == {"host": MERCY}          # never a key of another PC
    assert env(folder)["PC_KEYS"].split(",")[1] == f"{MERCY}={hashed}" and env(folder)["BLOCKED_HOSTS"] == "pc-lost.docketrun.in"
    before = files(folder)
    for args in (("--pc-hash", f"{MERCY}={sha('another')}"), ("--pc-hash", f"pc-a.docketrun.in={hashed}"),      # the same key twice
                 ("--pc-hash", f"pc-a.docketrun.in={sha('')}"), ("--pc-hash", "pc-a.docketrun.in=abc"), ("--pc", MERCY),
                 ("--pc-hash", f"cloud.docketrun.in={sha('b')}"), ("--block", "pc.example.org"), ("--drop", "pc-lost.docketrun.in"),
                 ("--domain", "example.org")):
        code, out = call(folder, *args)
        assert code == 1 and files(folder) == before, (args, out)
        assert sha("another") not in out and hashed not in out
    assert keys.main(["--dir", str(folder), "--drop", MERCY, "--unblock", "pc-lost.docketrun.in"]) == 0
    assert not (folder / f"line-{MERCY}").exists() and env(folder)["BLOCKED_HOSTS"] == "" and MERCY not in env(folder)["PC_KEYS"]


def test_a_new_join_secret_stands_beside_the_old_one(tmp_path):
    folder = tmp_path / "s"
    assert keys.main(["--dir", str(folder), "--init"]) == 0
    first = (folder / "join").read_text().split()
    assert env(folder)["PC_KEYS"] == ""
    for _ in range(2):
        assert keys.main(["--dir", str(folder), "--new-join"]) == 0
    both = (folder / "join").read_text().split()
    assert len(both) == 2 and first[0] not in both and env(folder)["JOIN_KEYS"] == f"{sha(both[0])},{sha(both[1])}"
    assert line.read((folder / "line").read_text())["join"] == both[0]
    assert keys.main(["--dir", str(folder), "--drop-old-join"]) == 0
    assert (folder / "join").read_text().split() == both[:1] and env(folder)["JOIN_KEYS"] == sha(both[0])


GO = shutil.which("go") or (str(Path.home() / ".local/bin/go") if (Path.home() / ".local/bin/go").exists() else None)


@pytest.mark.skipif(GO is None, reason="no Go on this PC")
def test_the_front_takes_what_it_writes(tmp_path, monkeypatch):
    folder = tmp_path / "s"
    lost = {"key": "1" * 64, "host": line.name_of_key("1" * 64, "docketrun.in")}
    assert keys.main(["--dir", str(folder), "--init", "--pc", GIRNI, "--block", lost["host"]]) == 0
    program = tmp_path / "vpc-front"
    subprocess.run([GO, "build", "-o", str(program), "."], cwd=ROOT / "front", check=True, timeout=300)
    front = subprocess.Popen([str(program)], env=env(folder) | {"LISTEN": "127.0.0.1:0", "HEALTH_LISTEN": "127.0.0.1:0"},
                             stderr=subprocess.PIPE, text=True)
    try:
        first = front.stderr.readline()
        port = int(first.split("listening on 127.0.0.1:")[1].split(",")[0])

        def connect(_address, timeout):             # as Traefik passes a connection on, with the line of the PC
            plain = socket.create_connection(("127.0.0.1", port), timeout)
            plain.sendall(b"PROXY TCP4 203.0.113.9 172.18.0.7 51234 8443\r\n")
            return plain

        monkeypatch.setattr(reach, "CONNECT", connect)
        read = line.read((folder / f"line-{GIRNI}").read_text())
        found = (read["front"]["addr"], read["join"], read["front"]["cert_sha256"])

        def link(pc: dict, join: str) -> dict:
            return reach.link(found[0], pc["host"], pc["key"], join, found[2])

        new = line.front_for(line.read((folder / "line").read_text()))
        assert link(read["pc"], "")["state"] == "ok"                    # its name by hand, with its key alone
        assert link(new, read["join"])["state"] == "ok"                 # a new PC, with the name that belongs to its key
        assert link(new, "0" * 64)["state"] == "refused"
        assert link(new | {"key": os.urandom(32).hex()}, read["join"]) == {"state": "refused", "why": ""}
        assert link(lost, read["join"]) == {"state": "refused", "why": "blocked"}
    finally:
        front.terminate()
        front.wait(timeout=30)
