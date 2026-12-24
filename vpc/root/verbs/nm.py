"""NetworkManager for the network verbs: what is there, what carries the link, and a change with its way back.

A way back has three legs, and each works alone (contracts 11): NetworkManager's checkpoint on the ports that are
touched, the undo that stands in pending-<id>.json before anything changes, and a profile that is only changed in
memory (--temporary) until Keep, so that a restart of the PC forgets it."""
from pathlib import Path

from vpc.common.protocol import VpcError

from . import nmcli
from .common import out

PUTBACK = Path(__file__).resolve().with_name("putback.py")
SECONDS = 60


def back(what: str, *args: str) -> list[str]:
    """A command of `undo["run"]`: see putback.py."""
    return ["/usr/bin/python3", "-I", "-B", str(PUTBACK), what, *args]


def settled(rctx) -> None:
    """While a change waits for Keep, nothing else of the network moves: saving one profile would save what is only
    tried, and the way back would lead somewhere else."""
    changes = rctx.core.changes
    if not changes.ready or any(change["kind"] != "count" for change in changes.all()):
        raise VpcError("busy", "Another change is still waiting. Keep it or take it back first.")


async def profiles(rctx) -> dict[str, nmcli.Profile]:
    return nmcli.profiles(await out(rctx, nmcli.PROFILES))


async def profile(rctx, uuid: str, types=(*nmcli.WIFI, *nmcli.CABLE)) -> nmcli.Profile:
    """The saved connection of one of these types, as NetworkManager lists it."""
    found = (await profiles(rctx)).get(uuid)
    if not found:
        raise VpcError("not_found", f"{rctx.config.pc} does not know that connection.")
    if found.type not in types:
        raise VpcError("refused", "That is another kind of connection.")
    return found


async def values(rctx, uuid: str, names: list[str]) -> dict[str, str]:
    """name -> value of a saved connection; what its kind does not have is empty."""
    text = await out(rctx, ["nmcli", "-t", "-f", ",".join(names), "connection", "show", "uuid", uuid])
    found = nmcli.values(text)
    return {name: found.get(name, "") for name in names}


async def ports(rctx) -> dict[str, nmcli.Port]:
    return nmcli.ports(await out(rctx, nmcli.PORTS))


async def wifi(rctx) -> nmcli.Port:
    """The Wi-Fi card, else not_supported."""
    for port in (await ports(rctx)).values():
        if port.type == "wifi":
            return port
    raise VpcError("not_supported", f"{rctx.config.pc} has no Wi-Fi.")


async def links(rctx) -> dict[str, str]:
    """port -> type of every real port that leads out now."""
    there = await ports(rctx)
    routed = set().union(*[nmcli.routed(await out(rctx, argv)) for argv in nmcli.ROUTES])
    return {name: there[name].type for name in routed
            if name in there and there[name].type in nmcli.REAL and there[name].state.startswith("connected")}


async def only_wifi(rctx) -> bool:
    """Whether nothing but Wi-Fi leads out. When nobody can tell, it is so."""
    return all(kind == "wifi" for kind in (await links(rctx)).values())


async def change(rctx, what: str, devices: list[str], apply, undo: list[list[str]], keep=None,
                 files: dict | None = None, new_profiles: bool = False) -> dict:
    """A `rev` change. After the checkpoint has gone back, `files` are put back and then the commands of undo run."""
    return {"change": await rctx.guard("rev", what, SECONDS, devices, apply=apply, keep=keep, new_profiles=new_profiles,
                                       undo={"files": files or {}, "run": undo})}


async def up(rctx, uuid: str, iface: str = "") -> None:
    await out(rctx, ["nmcli", "-w", "30", "connection", "up", "uuid", uuid, *(["ifname", iface] if iface else [])],
              timeout=35)
