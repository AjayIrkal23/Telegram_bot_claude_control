#!/usr/bin/env python3
"""The keys of the server's app (install.md 2): made once with --init, changed by name afterwards. They lie in a folder that only its user
can read. What stands there already is kept, and nothing secret is printed."""
import argparse
import base64
import datetime
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

NO_SERVER = "This folder has no server. It lies on the PC where the server was set up."
AFTER = "This counts after the next deploy of the server's app: vpc/server/update_front.py. A deploy needs your word."
HEX = re.compile(r"[0-9a-f]{64}")
EMPTY = hashlib.sha256(b"").hexdigest()                 # the front refuses it: anybody has the empty key
LABELS = """traefik.enable=true
traefik.tcp.routers.vpc.entrypoints=https
traefik.tcp.routers.vpc.rule=HostSNIRegexp(`^pc(-[a-z0-9]{{1,32}})?[.]{domain}\\z`)
traefik.tcp.routers.vpc.tls.passthrough=true
traefik.tcp.routers.vpc.service=vpc
traefik.tcp.services.vpc.loadbalancer.server.port=8443
traefik.tcp.services.vpc.loadbalancer.proxyprotocol.version=1
"""


class Refused(Exception):
    """Nothing was written. The sentence says why and holds no value."""


def sha(text: str) -> str:
    """A key is hashed as text, as `printf %s "$key" | sha256sum` does it."""
    return hashlib.sha256(text.encode()).hexdigest()


def digest(pc: dict) -> str:
    return pc.get("sha256") or sha(pc["key"])


def read_env(path: Path) -> dict[str, str]:
    """server.env: one NAME=value on each line."""
    out = {}
    for line in path.read_text().splitlines() if path.exists() else []:
        if line.strip() and not line.startswith("#"):
            name, separator, value = line.partition("=")
            if not separator:
                raise Refused(f"{path.name} has a line without =.")
            out[name] = value
    return out


def write(path: Path, data: str | bytes) -> bool:
    """Whole or not at all, for its user alone. False: it said that already."""
    data = data.encode() if isinstance(data, str) else data
    if path.exists() and path.read_bytes() == data:
        os.chmod(path, 0o600)
        return False
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".new-")      # 0600 from the start
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return True


def certificate() -> tuple[bytes, bytes]:
    """The one that every PC pins: self-signed, ECDSA P-256, ten years."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "vpc-link")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650)).sign(key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.PEM), key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def table(folder: Path, env: dict) -> dict[str, dict]:
    """The names that were given by hand: {"host": {"key"} or {"sha256"}}. What the server takes already stays in it."""
    path = folder / "keys.json"
    try:
        found = json.loads(path.read_text()) if path.exists() else {}
        for entry in filter(None, env.get("PC_KEYS", "").split(",")):
            host, _, value = entry.partition("=")
            found.setdefault(host.strip(), {"sha256": value.strip()})
        good = all(pc.get("key") or (HEX.fullmatch(pc["sha256"]) and pc["sha256"] != EMPTY) for pc in found.values())
    except (ValueError, KeyError, TypeError, AttributeError):
        good = False
    if not good:
        raise Refused("keys.json or PC_KEYS of server.env is not as it should be: each name needs a key or its hash.")
    return found


def change(pcs: dict, blocked: set, args, domain: str) -> None:
    rule = re.compile(rf"pc(-[a-z0-9]{{1,32}})?\.{re.escape(domain)}")

    def fits(host: str) -> str:
        if not rule.fullmatch(host):
            raise Refused(f"{host!r} is not a name that the server lets through: pc.{domain} or pc-<name>.{domain}.")
        return host

    for host in args.drop:
        if host not in pcs:
            raise Refused(f"{host!r} has no name by hand. A name that a PC made itself is taken away with --block.")
        del pcs[host]
    blocked.update(fits(host) for host in args.block)
    blocked.difference_update(args.unblock)
    for pair in args.pc_hash:
        host, _, value = pair.partition("=")
        fits(host)
        value = value.strip().lower()
        if not HEX.fullmatch(value) or value == EMPTY:
            raise Refused("--pc-hash takes <host>=<the 64 hex that `vpc status --front` prints at that PC>.")
        if host in pcs and digest(pcs[host]) != value:
            raise Refused(f"{host} has another key already. Take it out first: --drop {host}.")
        pcs.setdefault(host, {"sha256": value})
    if args.pc and "key" not in pcs.get(fits(args.pc), {}):
        if args.pc in pcs:
            raise Refused(f"{args.pc} has the key of another PC. Take it out first: --drop {args.pc}.")
        pcs[args.pc] = {"key": secrets.token_hex(32)}
    if len({digest(pc) for pc in pcs.values()}) != len(pcs):
        raise Refused("Two names have the same key. Each PC needs a key of its own.")


def run(args) -> list[str]:
    """Answers what to tell. Everything is checked before the first file is written."""
    folder = Path(args.dir).expanduser()
    crt, key = folder / "link.crt", folder / "link.key"
    if not crt.exists() and not args.init:
        raise Refused(NO_SERVER)
    env = read_env(folder / "server.env")
    domain = env.get("DOMAIN") or args.domain or "docketrun.in"
    if args.domain and args.domain != domain:
        raise Refused(f"This server stands at {domain}.")
    pcs = table(folder, env)
    blocked = {host for host in env.get("BLOCKED_HOSTS", "").split(",") if host}
    change(pcs, blocked, args, domain)
    path = folder / "join"
    join = path.read_text().split() if path.exists() else []
    if not all(HEX.fullmatch(secret) for secret in join):
        raise Refused("The file join holds something else than secrets of 64 hex.")
    if (taken := env.get("JOIN_KEYS")) and not any(sha(secret) in taken.split(",") for secret in join):
        raise Refused("server.env takes a join secret that the file join does not hold. Every joined PC has it: put the file back.")
    if args.new_join or not join:
        join = [secrets.token_hex(32), *join[:1]]
    if args.drop_old_join:
        join = join[:1]
    if crt.exists() != key.exists():
        raise Refused("link.crt and link.key belong together, and one of them is missing.")
    pem, private = (crt.read_bytes(), key.read_bytes()) if crt.exists() else certificate()
    for name, content in (("LINK_CERT", pem), ("LINK_KEY", private)):
        if env.setdefault(name, base64.b64encode(content).decode()) != base64.b64encode(content).decode():
            raise Refused(f"server.env and the file of {name} differ. One of them is not the server's.")
    env |= {"PC_KEYS": ",".join(f"{host}={digest(pc)}" for host, pc in pcs.items()),
            "JOIN_KEYS": ",".join(sha(secret) for secret in join), "BLOCKED_HOSTS": ",".join(sorted(blocked))}
    env.setdefault("DOMAIN", domain)
    env.setdefault("NEED_PROXY", "1")

    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    write(crt, pem)
    write(key, private)
    write(path, "".join(f"{secret}\n" for secret in join))
    write(folder / "keys.json", json.dumps(pcs, indent=1) + "\n")
    changed = write(folder / "server.env", "".join(f"{name}={value}\n" for name, value in env.items()))
    write(folder / "labels.txt", LABELS.format(domain=domain.replace(".", "[.]")))
    lines(folder, domain, pem, join[0], pcs)
    said = [f"The server's keys are in {folder}.", "Names given by hand: " + (", ".join(pcs) or "none")]
    said += ["Blocked: " + ", ".join(sorted(blocked))] if blocked else []
    return said + ([AFTER] if changed else ["Nothing changed for the server."])


def lines(folder: Path, domain: str, pem: bytes, join: str, pcs: dict) -> None:
    """The line of the server (contracts 27.2) for any PC, and one for each name given by hand."""
    der = x509.load_pem_x509_certificate(pem).public_bytes(serialization.Encoding.DER)
    front = {"addr": f"pc.{domain}:443", "cert_sha256": hashlib.sha256(der).hexdigest()}
    server = {"v": 1, "domain": domain, "front": front, "join": join}

    def line(data: dict) -> str:
        return "vpc1." + base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode().rstrip("=") + "\n"

    write(folder / "line", line(server))
    for host, pc in pcs.items():
        own = {"host": host} | ({"key": pc["key"]} if "key" in pc else {})
        write(folder / f"line-{host}", line(server | {"pc": own}))
    for old in folder.glob("line-*"):
        if old.name.removeprefix("line-") not in pcs:       # its name is not ours to give any more
            old.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The keys of the server's app. Nothing secret is printed.")
    parser.add_argument("--dir", default="~/.config/vpc-front")
    parser.add_argument("--domain")
    parser.add_argument("--init", action="store_true", help="set up a new server here")
    parser.add_argument("--pc", help="make a key and a name for this PC")
    for option, help_ in (("--pc-hash", "<host>=<sha256> of another PC"), ("--drop", "take away a name given by hand"),
                          ("--block", "refuse a name whatever it brings"), ("--unblock", "take a block back")):
        parser.add_argument(option, action="append", default=[], help=help_)
    parser.add_argument("--new-join", action="store_true", help="a new join secret, the old one beside it")
    parser.add_argument("--drop-old-join", action="store_true")
    try:
        print("\n".join(run(parser.parse_args(argv))))
    except Refused as why:
        print(why, file=sys.stderr)
        return 1
    except OSError as error:
        print(f"{error.filename}: {error.strerror}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
