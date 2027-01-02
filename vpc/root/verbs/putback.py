"""The last step of a way back in the network: a program of its own, run by undo.py (from the timer) or by vpc-root:

    /usr/bin/python3 -I -B /opt/vpc/vpc/root/verbs/putback.py port <iface> <uuid or ->   that connection, or none, on it
                                                              again <iface> <uuid>       the same, with its old settings
                                                              radio <uuid or ->          Wi-Fi on, and that one back
                                                              vpn <uuid> up|down
                                                              gone <uuid or name>        a profile that was only tried

It looks first and does only what is missing: NetworkManager's checkpoint has often put things back already, and then a
plain `connection down` would fail and he would be told that his PC is not as it was. It may run twice."""
import os
import re
import sys
import time
from glob import escape, glob
from pathlib import Path

if __package__ in (None, ""):               # started as a file: import from the folder that holds vpc/
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from vpc.common.protocol import VpcError  # noqa: E402
from vpc.root.verbs import nmcli  # noqa: E402

SETTLE = 12                                 # seconds in which NetworkManager comes back by itself
CERTS = "/root/.cert/nm-openvpn"            # where its OpenVPN plugin leaves the keys of an imported file
MEMORY = "/run/NetworkManager/system-connections"
IMPORTED = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}")
TAGS = "ca|cert|key|pkcs12|secret|tls-auth|tls-crypt|tls-crypt-v2|extra-certs|crl-verify"    # what it knows inline


class Failed(Exception):
    """One line that says what went wrong."""


def _out(run, argv: list[str]) -> str:
    rc, out, err = run(argv, timeout=25)
    if rc != 0:
        why = nmcli.why(err or out, f"{argv[0]} ended with {rc}")
        # this goes into the journal of the timer, where the line keeps its word
        raise Failed(f"Error: {why}" if f"Error: {why}" in (err or out) else why)
    return out


def _settled(run, uuid: str, sleep) -> bool:
    """Whether NetworkManager gets this connection up by itself."""
    for left in reversed(range(SETTLE)):
        now = nmcli.ports(_out(run, nmcli.PORTS)).values()
        if any(p.uuid == uuid and p.state.startswith("connected") for p in now):
            return True
        if left:
            sleep(1)
    return False


def port(run, iface: str, uuid: str, sleep=time.sleep) -> None:
    now = nmcli.ports(_out(run, nmcli.PORTS)).get(iface)
    if uuid == "-":
        if now and now.uuid:
            _out(run, ["nmcli", "-w", "15", "device", "disconnect", iface])
        return
    if now and now.uuid == uuid and _settled(run, uuid, sleep):
        return
    _out(run, ["nmcli", "-w", "14", "connection", "up", "uuid", uuid, "ifname", iface])


def again(run, iface: str, uuid: str, sleep=time.sleep) -> None:
    """A connection that still runs takes its settings as it runs. One that broke down over the new ones (an address
    that somebody else has) cannot, and is opened anew."""
    rc, _, _ = run(["nmcli", "device", "reapply", iface], timeout=25)
    if rc != 0:
        _out(run, ["nmcli", "-w", "14", "connection", "up", "uuid", uuid, "ifname", iface])
    else:
        port(run, iface, uuid, sleep)


def radio(run, uuid: str, sleep=time.sleep) -> None:
    _out(run, ["nmcli", "radio", "wifi", "on"])
    if uuid != "-" and not _settled(run, uuid, sleep):
        _out(run, ["nmcli", "-w", "12", "connection", "up", "uuid", uuid])


def vpn(run, uuid: str, wanted: str, sleep=time.sleep) -> None:
    found = nmcli.profiles(_out(run, nmcli.PROFILES)).get(uuid)
    if bool(found and found.active) != (wanted == "up"):
        _out(run, ["nmcli", "-w", "20", "connection", wanted, "uuid", uuid])


def gone(run, word: str, sleep=time.sleep) -> None:
    for found in nmcli.profiles(_out(run, nmcli.PROFILES)).values():
        if found.uuid == word or (found.type in nmcli.VPN and found.name == word):
            _out(run, ["nmcli", "connection", "delete", "uuid", found.uuid])
    for path in [f"{MEMORY}/vpc-{word}.nmconnection", *certificates(word)]:
        if os.path.lexists(path):
            os.unlink(path)


def certificates(name: str) -> list[str]:
    """The files that importing <name>.ovpn has left. name: one that vpn.py has let through, nothing else.
    The plugin calls them <name>-<tag in the file>.pem. The tag counts too, or `office` would take `office-2`'s."""
    if not IMPORTED.fullmatch(name):
        return []
    own = re.compile(rf"{re.escape(name)}-(?:{TAGS})\.pem")
    return [path for path in glob(f"{CERTS}/{escape(name)}-*.pem") if own.fullmatch(os.path.basename(path))]


def main(argv: list[str]) -> int:
    from vpc.root.config import load
    from vpc.root.runner import Runner
    try:
        {"port": port, "again": again, "radio": radio, "vpn": vpn, "gone": gone}[argv[0]](Runner(load()), *argv[1:])
    except (Failed, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    except VpcError as error:
        print(error.msg, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
