"""The topic `net` (contracts 10.4): the ports with what they carry, Wi-Fi as it is now, the internet, WARP, the proxy
and the hotspot. Everything is read from nmcli, ip, iw and /sys; what cannot be read is empty, never made up.

The rates are read at every turn. What needs a program is read again only when a look at /sys and /proc shows that the
network has changed, or after ten seconds (Wi-Fi signal, proxy), so that watching a page costs next to nothing."""
import asyncio
import json
import os
import re
import shutil
import time
from pathlib import Path

from ...root.verbs import nmcli
from .. import env as programs
from . import commands, counters, proxy

SHOWN = ("wifi", "ethernet", "wireguard", "tun", "gsm")
DEVICES = ["nmcli", "-t", "-f", "GENERAL,IP4,IP6", "device", "show"]
GENERAL = ["nmcli", "-t", "-f", "CONNECTIVITY,WIFI-HW,WIFI", "general", "status"]
LINK_WAIT = 10
# what changes when a link, an address, a route or a name server does
WATCHED = ("/proc/net/route", "/proc/net/if_inet6")
RESOLVED = "/run/NetworkManager/resolv.conf"


def look_for_change() -> tuple:
    """A print of the network that costs no program."""
    seen = [(name, counters.state(name)) for name in counters.names()]
    for path in WATCHED:
        try:
            seen.append(Path(path).read_bytes())
        except OSError:
            seen.append(b"")
    try:
        seen.append(os.stat(RESOLVED).st_mtime_ns)
    except OSError:
        seen.append(0)
    return tuple(seen)


class Cached:
    """What changes seldom and costs a call to a daemon: read again after ten seconds."""

    def __init__(self, read, clock=time.monotonic):
        self.read, self.clock, self.at, self.value = read, clock, None, None

    async def __call__(self, ctx):
        if self.at is None or self.clock() - self.at >= LINK_WAIT:
            self.value = await self.read(ctx)
            self.at = self.clock()
        return self.value


async def _warp(ctx) -> str | None:
    if not shutil.which("warp-cli"):
        return None
    try:
        found = json.loads(await commands.maybe(ctx, ["warp-cli", "-j", "status"], timeout=8) or "{}")
        return str(found["status"]).lower()
    except (ValueError, KeyError, TypeError):
        return None


async def _proxy(ctx) -> dict | None:
    return await proxy.read(ctx)


def parse_device(block: list[tuple[str, str]]) -> dict:
    """One device of `nmcli device show`: a field that repeats has `[1]`, `[2]` behind its name."""
    found: dict[str, list[str]] = {}
    for name, value in block:
        found.setdefault(re.sub(r"\[\d+\]$", "", name), []).append(value)
    one = {name: values[0] for name, values in found.items()}
    state = re.search(r"\((.*)\)$", one.get("GENERAL.STATE", ""))
    addresses = [a for a in found.get("IP6.ADDRESS", []) if not a.lower().startswith("fe80")]
    return {"iface": one.get("GENERAL.DEVICE", ""), "type": one.get("GENERAL.TYPE", ""),
            "state": state[1] if state else "", "connection": one.get("GENERAL.CONNECTION", "") or None,
            "uuid": one.get("GENERAL.CON-UUID", "") or None, "mac": one.get("GENERAL.HWADDR", "") or None,
            "ip4": (found.get("IP4.ADDRESS") or [None])[0], "ip6": (addresses or [None])[0],
            "gateway": one.get("IP4.GATEWAY") or one.get("IP6.GATEWAY") or None,
            "dns": [d for key in ("IP4.DNS", "IP6.DNS") for d in found.get(key, [])]}


def _shown(device: dict, hardware: list[str]) -> bool:
    kind, iface = device["type"], device["iface"]
    if kind not in SHOWN:
        return False
    if kind == "ethernet":
        return iface in hardware                # veth pairs of containers are ethernet too
    return kind != "tun" or device["state"].startswith("connected")


async def _wifi(ctx, iface: str, enabled: bool) -> dict:
    now = {"enabled": enabled, "iface": iface, "ssid": None, "signal": None, "bitrate": None, "freq": None}
    listed, link = await asyncio.gather(
        commands.maybe(ctx, ["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,FREQ", "device", "wifi", "list", "ifname",
                             iface, "--rescan", "no"]),
        commands.maybe(ctx, ["iw", "dev", iface, "link"]))
    for line in listed.splitlines():
        row = nmcli.fields(line)
        if len(row) == 4 and row[0] == "*":
            now.update(ssid=row[1], signal=int(row[2]) if row[2].isdigit() else None,
                       freq=int(row[3].split()[0]) if row[3][:1].isdigit() else None)
    if found := re.search(r"^\s*tx bitrate: ([\d.]+) MBit/s", link, re.M):
        now["bitrate"] = float(found[1])
    return now


async def _hotspot(ctx, wifi_uuid: str | None) -> dict:
    off = {"active": False, "ssid": None}
    if not wifi_uuid:
        return off
    text = await commands.maybe(ctx, ["nmcli", "-t", "-f", "802-11-wireless.mode,802-11-wireless.ssid",
                                      "connection", "show", "uuid", wifi_uuid])
    values = nmcli.values(text)
    if values.get("802-11-wireless.mode") != "ap":
        return off
    return {"active": True, "ssid": values.get("802-11-wireless.ssid") or None}


class Status:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.warp, self.proxy = Cached(_warp, clock), Cached(_proxy, clock)
        self.kept = None                                # (when, the print of the network, the answer without rates)

    def forget(self) -> None:
        """After a change of the agent's own that no print shows: the proxy."""
        self.kept = self.proxy.at = None

    async def read(self, ctx, args: dict) -> dict:
        seen = await programs.in_thread(look_for_change)
        if self.kept is None or self.kept[1] != seen or self.clock() - self.kept[0] >= LINK_WAIT:
            self.kept = (self.clock(), seen, await self._look(ctx))
        rates = await programs.in_thread(counters.RATES.read)
        answer = self.kept[2]
        devices = [device | dict(zip(("rx_bps", "tx_bps"), rates.get(device["iface"], (None, None))))
                   for device in answer["devices"]]
        return answer | {"devices": devices}

    async def _look(self, ctx) -> dict:
        text, general, v4, v6 = await asyncio.gather(
            commands.out(ctx, DEVICES), commands.out(ctx, GENERAL),
            commands.maybe(ctx, ["ip", "-j", "route", "show", "default"]),
            commands.maybe(ctx, ["ip", "-j", "-6", "route", "show", "default"]))
        row = nmcli.fields(general.strip()) + [""] * 3
        connectivity, hardware, wifi_on = row[0] or "unknown", row[1], row[2]
        uplinks = nmcli.routed(v4) | nmcli.routed(v6)
        ports = await programs.in_thread(counters.hardware)
        devices = []
        for block in commands.blocks(text):
            device = parse_device(block)
            if not _shown(device, ports):
                continue
            iface = device["iface"]
            devices.append(device | {
                "speed_mbps": counters.speed_mbps(iface), "uplink": iface in uplinks,
                "readonly": device["state"] in ("unmanaged", "connected (externally)")})
        card = next((d for d in devices if d["type"] == "wifi"), None)
        wifi = await _wifi(ctx, card["iface"], wifi_on == "enabled") if card and hardware != "missing" else None
        return {"devices": devices, "wifi": wifi, "connectivity": connectivity, "warp": await self.warp(ctx),
                "proxy": await self.proxy(ctx),
                "hotspot": await _hotspot(ctx, card and card["uuid"])}


STATUS = Status()
