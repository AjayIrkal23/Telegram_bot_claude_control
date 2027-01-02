"""The topics `wifi` (what is in reach, by name) and `net_saved` (what this PC knows). No password is ever asked for
here: nmcli gives one only with `-s`, and nothing below names a field of the security block."""
import base64
import ipaddress
import os
from functools import lru_cache
from pathlib import Path

from ...root.verbs import nmcli
from .. import env as programs
from ..context import VpcError
from . import commands

HOSTS = "/etc/hosts"
MOST_HOSTS = 500
WIFI = "802-11-wireless"
SCAN = ["nmcli", "-t", "-f", "IN-USE,SSID-HEX,SIGNAL,SECURITY,FREQ", "device", "wifi", "list", "--rescan", "no"]
FIELDS = ("connection.uuid", "connection.autoconnect-priority", "connection.metered", "ipv4.method", "ipv4.addresses",
          "ipv4.gateway", "ipv4.dns", "ipv4.ignore-auto-dns", "ipv6.method", f"{WIFI}.ssid",
          f"{WIFI}.cloned-mac-address", "802-3-ethernet.cloned-mac-address")
KINDS = (*nmcli.WIFI, *nmcli.CABLE, *nmcli.VPN)


async def profiles(ctx) -> list[tuple[nmcli.Profile, dict]]:
    """Every saved connection of Wi-Fi, cable and VPN with its values, in one call of nmcli."""
    found = [p for p in nmcli.profiles(await commands.out(ctx, nmcli.PROFILES)).values() if p.type in KINDS]
    if not found:
        return []
    argv = ["nmcli", "-t", "-f", ",".join(FIELDS), "connection", "show"]
    for profile in found:
        argv += ["uuid", profile.uuid]
    values = {}
    for block in commands.blocks(await commands.out(ctx, argv)):
        one = dict(block)
        values[one.get("connection.uuid")] = one
    return [(profile, values.get(profile.uuid, {})) for profile in found]


def _number(text: str, other: int = 0) -> int:
    return int(text) if text.lstrip("-").isdigit() else other


def connection(profile: nmcli.Profile, values: dict) -> dict:
    """One row of `net_saved`."""
    address, _, prefix = values.get("ipv4.addresses", "").split(",")[0].strip().partition("/")
    ipv4 = {"method": values.get("ipv4.method", ""), "dns": [d for d in values.get("ipv4.dns", "").split(",") if d],
            "auto_dns": values.get("ipv4.ignore-auto-dns") != "yes"}
    if address:
        ipv4.update(address=address, prefix=_number(prefix, 24))
    if values.get("ipv4.gateway"):
        ipv4["gateway"] = values["ipv4.gateway"]
    kind = {"802-11-wireless": "wifi", "802-3-ethernet": "ethernet"}.get(profile.type, profile.type)
    return {"uuid": profile.uuid, "name": profile.name, "type": kind, "autoconnect": profile.auto,
            "priority": _number(values.get("connection.autoconnect-priority", "0")), "active": profile.active,
            "device": profile.iface or None, "metered": values.get("connection.metered", "unknown"), "ipv4": ipv4,
            "ipv6": {"method": values.get("ipv6.method", "")},
            "mac": values.get(f"{WIFI}.cloned-mac-address") or values.get("802-3-ethernet.cloned-mac-address", "")}


def hosts(text: str) -> list[dict]:
    """One entry for every name of a line."""
    found = []
    for line in text.splitlines():
        words = line.split("#")[0].split()
        found += [{"ip": words[0], "name": name} for name in words[1:]]
    return found


def _elsewhere(entry: dict) -> bool:
    """Whether it names another device; what leads nowhere or back to this PC blocks a name, or is the system's own."""
    try:
        address = ipaddress.ip_address(entry["ip"])
    except ValueError:
        return False
    return not (address.is_loopback or address.is_unspecified)


def _read_hosts() -> dict:
    try:
        now = os.stat(HOSTS)
        return _entries(HOSTS, now.st_ino, now.st_mtime_ns, now.st_size)
    except OSError:
        return {"hosts": []}


@lru_cache(maxsize=1)
def _entries(path: str, *_state) -> dict:
    """The entries for the page, read again when the file has changed. One that blocks advertising has 100,000 of them,
    more than a message holds: then those of other devices come first, and `hosts_more` says how many are left out."""
    found = hosts(Path(path).read_text("utf-8", "replace"))
    if len(found) <= MOST_HOSTS:
        return {"hosts": found}
    found.sort(key=lambda entry: not _elsewhere(entry))
    return {"hosts": found[:MOST_HOSTS], "hosts_more": len(found) - MOST_HOSTS}


async def saved(ctx, args: dict) -> dict:
    try:
        found = await profiles(ctx)
    except VpcError as error:
        if error.code != "not_supported":
            raise
        found = []                              # the names of other devices are changed without NetworkManager too
    return {"rows": [connection(*pair) for pair in found], **await programs.in_thread(_read_hosts)}


def networks(text: str, known: dict[bytes, str]) -> list[dict]:
    """One row for every name in reach: the strongest of its access points, and the one in use."""
    best: dict[bytes, dict] = {}
    for line in text.splitlines():
        row = nmcli.fields(line)
        if len(row) != 5:
            continue
        try:
            ssid = bytes.fromhex(row[1])
        except ValueError:
            continue
        if not ssid:
            continue                                                # a hidden network has no name to show
        signal = _number(row[2])
        active = row[0] == "*"
        one = best.get(ssid)
        if one and (one["active"], one["signal"]) >= (active, signal):
            continue
        best[ssid] = {"ssid": ssid.decode("utf-8", "replace"),
                      "ssid_b64": base64.urlsafe_b64encode(ssid).decode().rstrip("="), "signal": signal,
                      "security": "" if row[3] == "--" else row[3],
                      "freq": _number(row[4].split()[0]) if row[4] else 0, "saved_uuid": known.get(ssid),
                      "active": active}
    return sorted(best.values(), key=lambda n: (not n["active"], -n["signal"], n["ssid"]))


async def wifi(ctx, args: dict) -> dict:
    known = {}
    for profile, values in await profiles(ctx):
        if profile.type in nmcli.WIFI and (name := values.get(f"{WIFI}.ssid")):
            known[name.encode()] = profile.uuid
    return {"rows": networks(await commands.out(ctx, SCAN), known)}
