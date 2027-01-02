"""What nmcli and ip print, as data. Shared by the verbs and by putback.py, which runs on its own. And the one place of
vpc-root that says what a PC without NetworkManager answers (contracts 29)."""
import functools
import json
from collections import namedtuple

from vpc.common.protocol import VpcError

NO_NM = "{pc} manages its network with systemd-networkd; that is changed at the PC."
RUNNING = ["nmcli", "-t", "-f", "RUNNING", "general"]
# the actions that go through nmcli; the firewall, the ports and the hosts file work on every PC
THROUGH_NM = ("net.device.set", "net.wifi.", "net.airplane_for", "net.hotspot.", "net.ip.set", "net.dns.set",
              "net.ipv6.set", "net.mac.set", "net.autoconnect", "net.metered", "net.vpn.")
PROFILES = ["nmcli", "-t", "-f", "UUID,TYPE,ACTIVE,DEVICE,AUTOCONNECT,NAME", "connection", "show"]
PORTS = ["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CON-UUID", "device", "status"]
ROUTES = (["ip", "-j", "route", "show", "default"], ["ip", "-j", "-6", "route", "show", "default"])
WIFI, CABLE, VPN = ("802-11-wireless",), ("802-3-ethernet",), ("vpn", "wireguard")
REAL = ("wifi", "ethernet", "gsm", "cdma", "bt")        # a tunnel or a bridge only rides on one of these

Profile = namedtuple("Profile", "uuid type active iface auto name")
Port = namedtuple("Port", "iface type state uuid")


def fields(line: str) -> list[str]:
    """One line of a list: nmcli writes `:` and `\\` inside a value as `\\:` and `\\\\`."""
    found, letters = [""], iter(line)
    for letter in letters:
        if letter == ":":
            found.append("")
        else:
            found[-1] += next(letters, "") if letter == "\\" else letter
    return found


def _lines(text: str) -> list[str]:
    """At line feeds only: a saved name may hold U+2028 or another character that splitlines() takes for a break."""
    return [line for line in text.split("\n") if line]


def profiles(text: str) -> dict[str, Profile]:
    rows = [fields(line) for line in _lines(text)]
    return {row[0]: Profile(row[0], row[1], row[2] == "yes", row[3], row[4] == "yes", row[5])
            for row in rows if len(row) == 6}


def ports(text: str) -> dict[str, Port]:
    rows = [fields(line) for line in _lines(text)]
    return {row[0]: Port(*row) for row in rows if len(row) == 4}


def values(text: str) -> dict[str, str]:
    """`connection show <one>`: name:value, never escaped there. The first line of a name counts, so a value with a line
    break cannot stand in for one that was asked for before it."""
    found: dict[str, str] = {}
    for line in _lines(text):
        name, _, value = line.partition(":")
        found.setdefault(name, value)
    return found


def routed(text: str) -> set[str]:
    """The ports that a default route goes out of; one over several ways names them in `nexthops`."""
    try:
        return {way["dev"] for route in json.loads(text or "[]") for way in (route, *route.get("nexthops", []))
                if "dev" in way}
    except (ValueError, KeyError, TypeError, AttributeError):
        return set()


def _checked(verb):
    @functools.wraps(verb)
    async def checked(rctx, args: dict, secret: dict):
        try:
            rc, out, _ = await rctx.run(RUNNING, timeout=10)
        except VpcError as error:           # an Ubuntu Server has no nmcli at all
            if error.code != "not_supported":
                raise
            rc, out = 1, ""
        if rc or out.strip() == "not running":
            raise VpcError("not_supported", NO_NM.format(pc=rctx.config.pc))
        return await verb(rctx, args, secret)
    return checked


def only_with_nm(verbs: dict) -> dict:
    """The verbs of an area; those of `THROUGH_NM` answer `not_supported` before anything of them runs."""
    return {act: _checked(verb) if act.startswith(THROUGH_NM) else verb for act, verb in verbs.items()}


def why(said: str, default: str) -> str:
    """The line of a failed command that says why. nmcli puts a hint behind it, so that is not the last one."""
    lines = said.strip().splitlines()
    errors = [line.removeprefix("Error:").strip() for line in lines if line.startswith("Error:")]
    return errors[0] if errors else lines[-1] if lines else default
