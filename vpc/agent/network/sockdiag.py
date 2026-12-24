"""The connected TCP sockets of this PC, asked from the kernel itself (netlink sock_diag, what `ss -tin` reads): no
program is started for it, and no user needs rights for it. A read takes a few milliseconds, where `ss -p`, which also
looks into every program for the owner of each socket, took 80 and more."""
import ipaddress
import socket
import struct

SOCK_DIAG = 4                           # the netlink family
BY_FAMILY = 20                          # SOCK_DIAG_BY_FAMILY
REQUEST_DUMP = 0x301                    # NLM_F_REQUEST | NLM_F_DUMP
ERROR, DONE = 2, 3
INFO, CGROUP_ID = 2, 21                 # attributes of an answer: struct tcp_info, and the id of the control group
# established, fin-wait-1, fin-wait-2, close-wait, last-ack, closing: what `ss` calls connected and what carries bytes
STATES = sum(1 << state for state in (1, 4, 5, 8, 9, 11))
HEADER = struct.Struct("=IHHII")        # length, type, flags, sequence, port
MESSAGE = 72                            # struct inet_diag_msg
ACKED, RECEIVED = 120, 128              # tcpi_bytes_acked and tcpi_bytes_received in struct tcp_info


def request(family: int, number: int) -> bytes:
    body = struct.pack("=BBBBI48x", family, socket.IPPROTO_TCP, 1 << (INFO - 1), 0, STATES)
    return HEADER.pack(HEADER.size + len(body), BY_FAMILY, REQUEST_DUMP, number, 0) + body


def _one(message: bytes) -> dict:
    family = message[0]
    peer = ipaddress.ip_address(message[24:28] if family == socket.AF_INET else message[24:40])
    found = {"sk": f"{int.from_bytes(message[44:52], 'little'):x}", "peer": getattr(peer, "ipv4_mapped", None) or peer,
             "inode": struct.unpack_from("=I", message, 68)[0], "sent": 0, "received": 0, "group": 0}
    at = MESSAGE
    while at + 4 <= len(message):
        length, kind = struct.unpack_from("=HH", message, at)
        if length < 4:
            break
        value = message[at + 4:at + length]
        if kind & 0x3FFF == INFO and len(value) >= RECEIVED + 8:
            found["sent"] = struct.unpack_from("=Q", value, ACKED)[0]
            found["received"] = struct.unpack_from("=Q", value, RECEIVED)[0]
        elif kind & 0x3FFF == CGROUP_ID and len(value) >= 8:
            found["group"] = struct.unpack_from("=Q", value)[0]
        at += (length + 3) & ~3                                  # attributes begin at multiples of four
    return found


def parse(data: bytes) -> tuple[list[dict], bool]:
    """The sockets in one answer of the kernel, and whether it was the last."""
    found, at = [], 0
    while at + HEADER.size <= len(data):
        length, kind, _, _, _ = HEADER.unpack_from(data, at)
        if kind == DONE:
            return found, True
        if kind == ERROR or length < HEADER.size:
            raise OSError("the kernel did not list the sockets")
        message = data[at + HEADER.size:at + length]
        if len(message) >= MESSAGE:
            found.append(_one(message))
        at += (length + 3) & ~3
    return found, False


def dump() -> list[dict]:
    """Every connected TCP socket. It blocks, for a few milliseconds: run it in a thread."""
    found = []
    with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, SOCK_DIAG) as netlink:
        netlink.settimeout(2)
        for number, family in enumerate((socket.AF_INET, socket.AF_INET6), 1):
            netlink.send(request(family, number))
            done = False
            while not done:
                rows, done = parse(netlink.recv(1 << 17))
                found += rows
    return found
