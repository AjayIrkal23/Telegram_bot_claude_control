"""net.device.set, a socket for a cable; net.ports, the numbers on which programs listen."""
import asyncio
import os
import pwd
import re

from vpc.common.protocol import VpcError

from . import nm
from .common import out

LISTENING = ["ss", "-H", "-tulpn"]


async def cable(rctx, args: dict, secret: dict) -> dict | None:
    """Off goes back by itself when the link may run over it. On always does: a cable goes before Wi-Fi, also one that
    leads nowhere."""
    nm.settled(rctx)
    iface, up = args["iface"], args["up"]
    port = (await nm.ports(rctx)).get(iface)
    if not port:
        raise VpcError("not_found", f"{rctx.config.pc} has no port {iface!r}.")
    if port.type != "ethernet":                     # Wi-Fi has a switch of its own, with a rule of its own
        raise VpcError("refused", f"{iface} is no port for a cable.")
    # the ends of containers and what another program holds: the app shows these as `readonly`
    if port.state in ("unmanaged", "connected (externally)"):
        raise VpcError("refused", f"NetworkManager does not manage {iface}.")
    if bool(port.uuid) == up:
        raise VpcError("refused", f"{iface} is {'on' if up else 'off'} already.")
    if port.state == "unavailable":
        raise VpcError("refused", f"No cable is plugged into {iface}.")

    argv = ["nmcli", "-w", "30", "device", "connect" if up else "disconnect", iface]
    if not up and not await nm.carries(rctx, iface):
        return await nm.direct(rctx, argv, timeout=35)

    async def apply() -> None:
        await nm.call(rctx, argv, timeout=35)
    # `connect` makes a profile where none fits, which would join by itself later: the way back takes it away
    return await nm.change(rctx, f"Port {iface} {'on' if up else 'off'}", [iface], apply,
                           [nm.back("port", iface, "-" if up else port.uuid)], new_profiles=up)


def listening(text: str) -> list[dict]:
    """Lines of ss: proto state recv send address:port peer users:(("name",pid=7,fd=3),...)"""
    rows = []
    for line in text.splitlines():
        words = line.split(None, 6)
        addr, _, port = words[4].rpartition(":") if len(words) > 5 else ("", "", "")
        if words[:1] in (["tcp"], ["udp"]) and port.isdigit():
            who = re.search(r'\(\("(.*?)",pid=(\d+)', words[6]) if len(words) > 6 else None
            rows.append({"proto": words[0], "addr": re.sub(r"[\[\]]", "", addr), "port": int(port),
                         "process": who[1] if who else "", "pid": int(who[2]) if who else None})
    return rows


def _owner(pid: int | None) -> str:
    try:
        return pwd.getpwuid(os.stat(f"/proc/{pid}").st_uid).pw_name if pid else ""
    except (OSError, KeyError):
        return ""


async def listed(rctx, args: dict, secret: dict) -> dict:
    rows = listening(await out(rctx, LISTENING))
    return {"rows": await asyncio.to_thread(lambda: [{**row, "user": _owner(row["pid"])} for row in rows])}
