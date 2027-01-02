"""The names of the test: the columns of the table, the domain below which the test's PCs live, and the resolver of a
machine. As a program inside a machine it answers, on 127.0.0.77, every name below `machines.internal` with the address
that /etc/hosts gives that name itself: the stand-in front (test-machines.md 2). Standard library only."""
import socket
import struct

DOMAIN = "machines.internal"
RESOLVER = "127.0.0.77"
COLUMNS = ("22.04-wayland", "22.04-x11", "24.04-wayland", "24.04-x11", "26.04-wayland", "26.10-wayland",
           "22.04-server", "24.04-server", "26.04-server", "joined", "girni", "mercy")
BUILT = ("22.04-x11", "22.04-server", "26.04-wayland")       # the others are never made: their cells are "not tried"
REAL = ("girni", "mercy")                                    # columns of real PCs: no case of cases/ ever starts there
WIFI_LOCKED, WIFI_PASSWORD, WIFI_OPEN = "vpc-test-locked", "test-wifi-1234", "vpc-test-open"   # of the radio in a machine


def address(hosts: str = "/etc/hosts", domain: str = DOMAIN) -> str | None:
    """The address that the hosts file gives the domain itself."""
    try:
        with open(hosts, encoding="utf-8") as file:
            for line in file:
                words = line.split("#")[0].split()
                if domain in words[1:]:
                    return words[0]
    except OSError:
        pass
    return None


def answer(query: bytes, to: str | None, domain: str = DOMAIN) -> bytes | None:
    """The DNS answer to a query of one question; None for what cannot be read."""
    try:
        ident, flags, count = struct.unpack("!HHH", query[:6])
        if count != 1 or flags & 0x8000:
            return None
        labels, at = [], 12
        while query[at]:
            labels.append(query[at + 1:at + 1 + query[at]].decode("ascii").lower())
            at += 1 + query[at]
        kind, group = struct.unpack("!HH", query[at + 1:at + 5])
    except (struct.error, IndexError, UnicodeDecodeError):
        return None
    name = ".".join(labels)
    ours = to is not None and (name == domain or name.endswith("." + domain))
    records = socket.inet_aton(to) if ours and kind == 1 and group == 1 else b""
    head = struct.pack("!HHHHHH", ident, 0x8580 if ours else 0x8583, 1, 1 if records else 0, 0, 0)
    body = query[12:at + 5]
    if records:
        body += struct.pack("!HHHIH", 0xC00C, 1, 1, 60, 4) + records
    return head + body


def serve(host: str = RESOLVER, port: int = 53, hosts: str = "/etc/hosts") -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
        server.bind((host, port))
        while True:
            query, sender = server.recvfrom(512)
            made = answer(query, address(hosts))
            if made:
                server.sendto(made, sender)


if __name__ == "__main__":
    serve()
