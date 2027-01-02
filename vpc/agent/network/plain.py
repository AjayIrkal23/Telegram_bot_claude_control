"""The ports of a PC without NetworkManager (contracts 29): interfaces, addresses and routes from `ip -j`, name servers
from `resolvectl`, in the fields of the topic `net`. The app changes none of them, so every port is `readonly`."""
import asyncio
import json
import re

from ...root.verbs import nmcli
from .. import env as programs
from . import commands, counters

LINKS = ["ip", "-d", "-j", "address", "show"]
SERVERS = ["resolvectl", "dns"]


def name_servers(text: str) -> dict[str, list[str]]:
    """Port -> its name servers, "" -> those set for the whole PC: `Link 2 (enp0s2): 10.0.2.3 fec0::3`, one line for
    each, which resolvectl breaks at 80 columns and goes on below it."""
    text = re.sub(r"\n[ \t]+", " ", text)
    return {found[1] or "": found[2].split()
            for found in re.finditer(r"^(?:Global|Link \d+ \(([^)]+)\)):(.*)$", text, re.M)}


def gateways(*routes: str) -> dict[str, str]:
    """Port -> gateway of its default route, the first one named."""
    found: dict[str, str] = {}
    for text in routes:
        try:
            for route in json.loads(text or "[]"):
                for way in (route, *route.get("nexthops", [])):
                    if "gateway" in way and "dev" in way:
                        found.setdefault(way["dev"], way["gateway"])
        except (ValueError, TypeError, AttributeError):
            pass
    return found


def _address(link: dict, family: str) -> str | None:
    """The first address that is good beyond the cable."""
    return next((f"{a['local']}/{a['prefixlen']}" for a in link.get("addr_info", [])
                 if a.get("family") == family and a.get("scope") != "link" and "local" in a), None)


def device(link: dict, hardware: list[str], wireless: list[str]) -> dict:
    """One entry of `ip -j address show`, in the words that NetworkManager uses for the same port."""
    iface, flags = link.get("ifname", ""), link.get("flags", [])
    kind = link.get("linkinfo", {}).get("info_kind", "")
    if iface in wireless:
        kind = "wifi"
    elif not kind and iface in hardware and link.get("link_type") == "ether":
        kind = "ethernet"
    ip4, ip6 = _address(link, "inet"), _address(link, "inet6")
    if "UP" not in flags:
        state = "disconnected"
    elif "LOWER_UP" not in flags:
        state = "unavailable"
    else:
        state = "connected" if ip4 or ip6 else "disconnected"
    return {"iface": iface, "type": kind, "state": state, "connection": None, "uuid": None,
            "mac": link["address"].upper() if link.get("link_type") == "ether" and link.get("address") else None,
            "ip4": ip4, "ip6": ip6}


async def _radio(ctx, iface: str, flags: list[str]) -> dict:
    """A card that is run without NetworkManager: what `iw` says of its link. The signal it gives is in dBm, not in per
    cent, so it stays empty."""
    link = await commands.maybe(ctx, ["iw", "dev", iface, "link"])
    found = {key: re.search(pattern, link, re.M) for key, pattern in (
        ("ssid", r"^\s*SSID: (.+)$"), ("freq", r"^\s*freq: (\d+)"), ("bitrate", r"^\s*tx bitrate: ([\d.]+) MBit/s"))}
    return {"enabled": "UP" in flags, "iface": iface, "ssid": found["ssid"] and found["ssid"][1], "signal": None,
            "freq": found["freq"] and int(found["freq"][1]),
            "bitrate": found["bitrate"] and float(found["bitrate"][1])}


async def look(ctx, shown: tuple) -> tuple[list[dict], dict | None]:
    """(devices, the Wi-Fi card as it is now). `shown`: the kinds of port that the page lists besides the one that
    leads out."""
    text, v4, v6, servers = await asyncio.gather(
        commands.out(ctx, LINKS),
        commands.maybe(ctx, ["ip", "-j", "route", "show", "default"]),
        commands.maybe(ctx, ["ip", "-j", "-6", "route", "show", "default"]),
        commands.maybe(ctx, SERVERS))
    links = json.loads(text or "[]")
    uplinks, ways, resolvers = nmcli.routed(v4) | nmcli.routed(v6), gateways(v4, v6), name_servers(servers)
    hardware, wireless = await programs.in_thread(counters.hardware), await programs.in_thread(counters.wireless)
    devices, card = [], None
    for link in links:
        one = device(link, hardware, wireless)
        iface, kind = one["iface"], one["type"]
        listed = (kind in shown and (kind != "ethernet" or iface in hardware)
                  and (kind != "tun" or one["state"] == "connected"))
        if iface not in uplinks and not listed:
            continue
        dns = resolvers.get(iface) or (resolvers.get("", []) if iface in uplinks else [])
        devices.append(one | {"gateway": ways.get(iface), "dns": dns,
                              "speed_mbps": counters.speed_mbps(iface), "uplink": iface in uplinks, "readonly": True})
        if kind == "wifi" and card is None:
            card = (iface, link.get("flags", []))
    return devices, await _radio(ctx, *card) if card else None
