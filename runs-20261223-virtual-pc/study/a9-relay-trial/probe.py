"""Read-only network probes for the relay study. Prints no address of the owner, only properties.

usage: probe.py h2|quic|nat
"""
import os
import socket
import ssl
import struct
import sys

HOST = "cloud.docketrun.in"  # an existing name on the same Traefik
SERVER = "51.21.151.81"


def h2_settings():
    ctx = ssl.create_default_context()
    ctx.set_alpn_protocols(["h2"])
    with socket.create_connection((SERVER, 443), 10) as raw, ctx.wrap_socket(raw, server_hostname=HOST) as s:
        print("alpn:", s.selected_alpn_protocol())
        s.sendall(b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n" + struct.pack(">I", 0)[1:] + b"\x04\x00" + struct.pack(">I", 0))
        buf = b""
        while len(buf) < 9 or len(buf) < 9 + int.from_bytes(buf[:3], "big"):
            buf += s.recv(4096)
        length, ftype = int.from_bytes(buf[:3], "big"), buf[3]
        names = {1: "HEADER_TABLE_SIZE", 3: "MAX_CONCURRENT_STREAMS", 4: "INITIAL_WINDOW_SIZE", 5: "MAX_FRAME_SIZE",
                 6: "MAX_HEADER_LIST_SIZE", 8: "ENABLE_CONNECT_PROTOCOL"}
        got = {}
        for off in range(9, 9 + length, 6):
            ident, value = struct.unpack(">HI", buf[off:off + 6])
            got[names.get(ident, ident)] = value
        print("first frame type:", ftype, "(4 = SETTINGS)", got)


def quic_version_negotiation():
    dcid, scid = os.urandom(8), os.urandom(8)
    packet = bytes([0xC0]) + bytes.fromhex("1a2a3a4a") + bytes([8]) + dcid + bytes([8]) + scid
    packet += b"\x00" * (1200 - len(packet))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(3)
        for attempt in range(3):
            s.sendto(packet, (SERVER, 443))
            try:
                data, _ = s.recvfrom(2048)
            except socket.timeout:
                continue
            version = data[1:5].hex()
            tail = data[5 + 1 + data[5]:]
            tail = tail[1 + tail[0]:]
            versions = [tail[i:i + 4].hex() for i in range(0, len(tail), 4)]
            print(f"UDP 443 answers: version field {version} (00000000 = version negotiation), offers {versions[:4]}")
            return
        print("UDP 443: no answer in 3 tries (blocked, or no QUIC)")


def stun(sock, server):
    tid = os.urandom(12)
    sock.sendto(struct.pack(">HHI", 1, 0, 0x2112A442) + tid, server)
    data, _ = sock.recvfrom(2048)
    pos = 20
    while pos < len(data):
        kind, length = struct.unpack(">HH", data[pos:pos + 4])
        if kind == 0x0020:  # XOR-MAPPED-ADDRESS
            port = struct.unpack(">H", data[pos + 6:pos + 8])[0] ^ 0x2112
            addr = bytes(a ^ b for a, b in zip(data[pos + 8:pos + 12], bytes.fromhex("2112a442")))
            return socket.inet_ntoa(addr), port
        pos += 4 + length + (-length % 4)
    raise RuntimeError("no mapped address")


def nat():
    servers = [("stun.l.google.com", 19302), ("stun.cloudflare.com", 3478), ("stun1.l.google.com", 19302)]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("0.0.0.0", 0))
        s.settimeout(4)
        local_port = s.getsockname()[1]
        seen = []
        for name, port in servers:
            try:
                seen.append(stun(s, (socket.gethostbyname(name), port)))
            except (OSError, RuntimeError) as e:
                print(f"{name}: {type(e).__name__}")
        if len(seen) >= 2:
            print("same public address for all servers:", len({a for a, _ in seen}) == 1,
                  "| same public port for all servers:", len({p for _, p in seen}) == 1,
                  "| public port equals local port:", seen[0][1] == local_port,
                  "| answers:", len(seen))


{"h2": h2_settings, "quic": quic_version_negotiation, "nat": nat}[sys.argv[1]]()
