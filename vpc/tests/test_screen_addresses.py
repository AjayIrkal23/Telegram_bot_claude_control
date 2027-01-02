"""The addresses of the direct path (`ice.prepare`): which ones the PC gives and takes, and that it opens no ports."""
import subprocess

import pytest
from test_screen_rtc import NOBODY, direct
from test_screen_rtc_peer import registry, run  # noqa: F401
from test_screen_world import PYTHON, needs

pytestmark = [needs(PYTHON), direct]

ROUTER = """
import socket, struct
ALL = ("239.255.255.250", 1900)                                     # where programs ask for a router with UPnP
ear = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
ear.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
ear.bind(("", ALL[1]))
ear.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(ALL[0]) + socket.inet_aton("10.77.0.1"))
ear.setblocking(False)

def questions():
    found = []
    while True:
        try:
            found.append(ear.recv(4096))
        except BlockingIOError:
            return found

assert peer.offer(sys.argv[2])
assert any("candidate" in one for one in heard(2.5))
assert questions() == []
socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"M-SEARCH", ALL)
heard(0.2)
assert questions() == [b"M-SEARCH"]                                 # so a question would have been heard
"""
KINDS = """
UDP = "candidate:1 1 {} 2113937151 192.0.2.9 46349 typ host"
TCP = "candidate:2 1 {} 1518280447 192.0.2.9 9 typ host tcptype active"
passed = []
peer._add = lambda mline, text: passed.append(text)
assert peer.offer(sys.argv[2] + "".join(f"a={one}\\r\\n" for one in (UDP.format("udp"), TCP.format("tcp"))))
peer.candidate(0, TCP.format("TCP"))
peer.candidate(0, UDP.format("UDP"))
assert passed == [UDP.format("udp"), UDP.format("UDP")], passed     # those in the offer too, not only those after it
ours, end = [], time.monotonic() + 8
while not ours and time.monotonic() < end:
    ours = [one["candidate"].split()[2] for one in heard(0.5) if "candidate" in one]
assert ours and set(ours) == {"UDP"}, ours
"""
# A network of its own with one address and nothing behind it.
ALONE = ["unshare", "-rn", "sh", "-c", "ip link set lo up && ip link add d0 type dummy && ip addr add 10.77.0.1/24 dev d0 "
         "&& ip link set d0 up multicast on && ip route add default dev d0 && exec \"$@\"", "sh"]


def test_the_router_is_not_asked_to_open_ports(registry):  # noqa: F811
    """libnice has UPnP on: it opened ports to this PC for ever and never took them back."""
    if subprocess.run([*ALONE, "true"], capture_output=True).returncode:
        pytest.skip("not here: a network of its own (`unshare -rn`)")
    run(ROUTER, registry, "\r\n".join(NOBODY), before=ALONE)


def test_no_addresses_for_tcp(registry):  # noqa: F811
    """They are two of three, and each costs libnice a list of all networks of the PC. With 60 networks of Docker ours
    came after 2.5 s, the path opened after 2.4 to 2.9 s or not within its four; without them after 1.2 to 2.2 s."""
    run(KINDS, registry, "\r\n".join(NOBODY))
