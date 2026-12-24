"""What nmcli and ip print, as data. Shared by the verbs and by putback.py, which runs on its own."""
import json
from collections import namedtuple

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


def profiles(text: str) -> dict[str, Profile]:
    rows = [fields(line) for line in text.splitlines()]
    return {row[0]: Profile(row[0], row[1], row[2] == "yes", row[3], row[4] == "yes", row[5])
            for row in rows if len(row) == 6}


def ports(text: str) -> dict[str, Port]:
    rows = [fields(line) for line in text.splitlines()]
    return {row[0]: Port(*row) for row in rows if len(row) == 4}


def values(text: str) -> dict[str, str]:
    """`connection show <one>`: name:value, never escaped there. The first line of a name counts, so a value with a line
    break cannot stand in for one that was asked for before it."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        name, _, value = line.partition(":")
        found.setdefault(name, value)
    return found


def routed(text: str) -> set[str]:
    """The ports that a default route goes out of."""
    try:
        return {route["dev"] for route in json.loads(text or "[]")}
    except (ValueError, KeyError, TypeError):
        return set()
