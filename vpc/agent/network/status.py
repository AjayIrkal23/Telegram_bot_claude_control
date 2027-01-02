"""The topic `net` (contracts 10.4): the ports with what they carry, Wi-Fi as it is now, the internet, WARP, the proxy
and the hotspot. Everything is read from nmcli, ip, iw and /sys (without NetworkManager: plain.py); what cannot be read
is empty, never made up.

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
from ..context import VpcError
from . import commands, counters, plain, proxy, wifi

SHOWN = ("wifi", "ethernet", "wireguard", "tun", "gsm")
DEVICES = ["nmcli", "-t", "-f", "GENERAL,IP4,IP6", "device", "show"]
GENERAL = ["nmcli", "-t", "-f", "CONNECTIVITY,WIFI-HW,WIFI", "general", "status"]
LINK_WAIT = 10
# what changes when a link, an address, a route or a name server does
WATCHED = ("/proc/net/route", "/proc/net/if_inet6", "/run/systemd/resolve/resolv.conf")     # the last: networkd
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


async def _warp(ctx) -> str | None:
    if not shutil.which("warp-cli"):
        return None
    try:
        found = json.loads(await commands.maybe(ctx, ["warp-cli", "-j", "status"], timeout=8) or "{}")
        return str(found["status"]).lower()
    except (ValueError, KeyError, TypeError):
        return None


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
    """Of the ports that do not lead out. The one that does is always shown, also when it is a bridge or a bond."""
    kind, iface = device["type"], device["iface"]
    if kind not in SHOWN:
        return False
    if kind == "ethernet":
        return iface in hardware                # veth pairs of containers are ethernet too
    return kind != "tun" or device["state"].startswith("connected")


async def _wifi(ctx, iface: str, enabled: bool) -> dict:
    now = {"enabled": enabled, "iface": iface, "ssid": None, "signal": None, "bitrate": None, "freq": None}
    listed, link = await asyncio.gather(commands.maybe(ctx, [*wifi.SCAN, "ifname", iface]),
                                        commands.maybe(ctx, ["iw", "dev", iface, "link"]))
    if (first := next(iter(wifi.networks(listed, {})), None)) and first["active"]:
        now.update(ssid=first["ssid"], signal=first["signal"], freq=first["freq"] or None)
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
        self.clock, self.changes = clock, 0
        self.kept = None        # (when, the print of the network, the answer without rates, device -> port)

    def forget(self) -> None:
        """After a change of the agent's own that no print shows: the proxy."""
        self.kept = None
        self.changes += 1

    async def read(self, ctx, args: dict) -> dict:
        # net.warp and the other changes of vpc-root with a way back need not move a link or a route: while one waits for Keep
        # nothing is kept, and when it has ended, kept or not, one more look follows
        changes = getattr(ctx.app, "changes", None)
        waits = bool(changes and changes.busy())
        seen, kept = (await programs.in_thread(look_for_change), waits), self.kept
        if waits or kept is None or kept[1] != seen or self.clock() - kept[0] >= LINK_WAIT:
            changes = self.changes
            kept = (self.clock(), seen, *await self._look(ctx))
            if changes == self.changes:         # else this look may have read what held before the change
                self.kept = kept
        rates = await programs.in_thread(counters.RATES.read)
        _, _, answer, carried_by = kept
        devices = [device | dict(zip(("rx_bps", "tx_bps"), rates.get(carried_by[device["iface"]], (None, None))))
                   for device in answer["devices"]]
        return answer | {"devices": devices}

    async def _without(self, ctx) -> tuple[dict, dict[str, str]]:
        """The same answer on a PC without NetworkManager: whether the internet is there nobody says, so nor do we."""
        devices, radio = await plain.look(ctx, SHOWN)
        return {"devices": devices, "wifi": radio, "connectivity": "unknown", "warp": await _warp(ctx),
                "proxy": await proxy.read(ctx), "hotspot": {"active": False, "ssid": None}
                }, {device["iface"]: device["iface"] for device in devices}

    async def _look(self, ctx) -> tuple[dict, dict[str, str]]:
        try:
            text, general, v4, v6 = await asyncio.gather(
                commands.out(ctx, DEVICES), commands.out(ctx, GENERAL),
                commands.maybe(ctx, ["ip", "-j", "route", "show", "default"]),
                commands.maybe(ctx, ["ip", "-j", "-6", "route", "show", "default"]))
        except VpcError as error:
            if error.code != "not_supported":
                raise
            return await self._without(ctx)
        row = nmcli.fields(general.strip()) + [""] * 3
        connectivity, hardware, wifi_on = row[0] or "unknown", row[1], row[2]
        uplinks = nmcli.routed(v4) | nmcli.routed(v6)
        ports = await programs.in_thread(counters.hardware)
        devices, carried_by = [], {}
        for block in commands.blocks(text):
            device = parse_device(block)
            iface = device["iface"]
            port = dict(block).get("GENERAL.IP-IFACE") or iface     # a modem's traffic goes through a port of its own
            if port not in uplinks and not _shown(device, ports):
                continue
            carried_by[iface] = port
            devices.append(device | {
                "speed_mbps": counters.speed_mbps(port), "uplink": port in uplinks,
                "readonly": device["state"] in ("unmanaged", "connected (externally)")})
        card = min((d for d in devices if d["type"] == "wifi"), default=None,
                   key=lambda d: not d["state"].startswith("connected"))
        radio = await _wifi(ctx, card["iface"], wifi_on == "enabled") if card and hardware != "missing" else None
        return {"devices": devices, "wifi": radio, "connectivity": connectivity, "warp": await _warp(ctx),
                "proxy": await proxy.read(ctx), "hotspot": await _hotspot(ctx, card and card["uuid"])}, carried_by


STATUS = Status()
