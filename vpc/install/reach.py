"""What answers at an address (contracts 27.2, 28.3): the front of his server, a PC of his, or nothing. A link to the
front checks the certificate against the fingerprint of the line before a byte of the key or the join secret goes out."""
import hashlib
import http.client
import json
import socket
import ssl
import subprocess

PROTOCOL = "vpc-link/1"
CONNECT = socket.create_connection          # a test points it at its own server
NO_NETWORK = "This PC has no network. Connect it; the setup goes on by itself."
DOWN = "Your server ({}) does not answer."
OTHER = "The server that answers is not yours. Nothing was sent."
REFUSED = {
    "limit": "Your server has taken many new PCs within an hour. It goes on by itself.",
    "full": "Your server has 50 PCs. Take one off first.",
    "blocked": "This PC is blocked at your server.",
    "": "The server does not take this PC. It may still have the older version, or the line is out of date.",
}


def online(run=subprocess.run) -> bool:
    try:
        return run(["ip", "route", "get", "1.1.1.1"], capture_output=True, timeout=5, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return True                         # not knowing is no reason to say that there is none


def _unsigned() -> ssl.SSLContext:
    """No authority signs the certificate of the front: it has to be exactly the one that the line names."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.set_alpn_protocols([PROTOCOL])
    return context


def _address(addr: str) -> tuple[str, int]:
    name, _, port = addr.rpartition(":")
    return name, int(port)


def link(addr: str, host: str, key: str, join: str, cert_sha256: str, timeout: float = 10) -> dict:
    """One link as the door makes it, closed at once: {"state": "ok" | "down" | "cert" | "refused", "why"}."""
    try:
        with CONNECT(_address(addr), timeout) as plain, \
                _unsigned().wrap_socket(plain, server_hostname=host) as secure:
            seen = secure.getpeercert(binary_form=True) or b""
            if hashlib.sha256(seen).hexdigest() != cert_sha256:
                return {"state": "cert"}
            hello = {"v": 1, "host": host, "key": key} | ({"join": join} if join else {})
            secure.sendall((json.dumps(hello) + "\n").encode())
            with secure.makefile("rb") as lines:
                raw = lines.readline(4096)
    except (OSError, ValueError):
        return {"state": "down"}
    try:
        answer = json.loads(raw)
        if answer["ok"] is True:
            return {"state": "ok"}
        why = str(answer.get("why", ""))
    except (ValueError, KeyError, TypeError, AttributeError):
        why = ""                            # closed without a word
    return {"state": "refused", "why": why if why in REFUSED else ""}


def is_front(server: str, port: int = 443, timeout: float = 5) -> bool:
    """Whether a front of ours answers there: it alone takes the protocol of a link."""
    try:
        with CONNECT((server, port), timeout) as plain, \
                _unsigned().wrap_socket(plain, server_hostname=server) as secure:
            return secure.selected_alpn_protocol() == PROTOCOL
    except (OSError, ValueError):
        return False


def get(host: str, path: str, timeout: float = 5, verified: bool = True) -> tuple[int, bytes]:
    """(status, body) of https://host/path, no redirect followed; (0, b"") when nothing trustworthy answers."""
    context = ssl.create_default_context()
    if not verified:                        # --staging: the certificate is one of the test service
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    connection = http.client.HTTPSConnection(host, timeout=timeout, context=context)
    try:
        connection.request("GET", path)
        answer = connection.getresponse()
        return answer.status, answer.read(8 << 20)
    except (OSError, ValueError, http.client.HTTPException):
        return 0, b""
    finally:
        connection.close()


def config_of(host: str, verified: bool = True) -> dict | None:
    """`/config.json` of a PC of his that runs at that address; it is read, nothing is sent."""
    status, body = get(host, "/config.json", verified=verified)
    try:
        found = json.loads(body) if status == 200 else None
    except ValueError:
        return None
    return found if isinstance(found, dict) and isinstance(found.get("pc"), str) and "pcs" in found else None
