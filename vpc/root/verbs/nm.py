"""NetworkManager for the network verbs: what is there, what carries the link, and a change with its way back.

A way back has three legs, and each works alone (contracts 11): NetworkManager's checkpoint on the ports that are
touched, the undo that stands in pending-<id>.json before anything changes, and a profile that is only changed in
memory (--temporary) until Keep, so that a restart of the PC forgets it."""
from pathlib import Path

from vpc.common.protocol import VpcError

from . import nmcli
from .common import last, out

PUTBACK = Path(__file__).resolve().with_name("putback.py")
SECONDS = 60


def back(what: str, *args: str) -> list[str]:
    """A command of `undo["run"]`: see putback.py."""
    return ["/usr/bin/python3", "-I", "-B", str(PUTBACK), what, *args]


def settled(rctx) -> None:
    """While a change waits for Keep, nothing else of the network moves: saving one profile would save what is only
    tried, and the way back would lead somewhere else."""
    changes = rctx.core.changes
    if not changes.ready:
        raise VpcError("busy", "One moment, an earlier change is being taken back.")
    if any(change["kind"] != "count" for change in changes.all()):
        raise VpcError("busy", "Another change is still waiting. Keep it or take it back first.")


async def call(rctx, argv: list[str], **more) -> None:
    """An nmcli that changes something and has to end well, else `failed` with its reason. That is the line `Error:`:
    before it may stand a warning (an update waits for a restart), after it a hint to look into the journal."""
    rc, text, err = await rctx.run(argv, **more)
    if rc == 0:
        return
    lines = [line.strip() for line in (err or text).splitlines() if line.strip()]
    why = next((line for line in lines if line.startswith("Error:")), lines[0] if lines else "")
    why = last(why.removeprefix("Error:"), f"nmcli ended with {rc}.")
    if "secrets" in why.lower():                    # its word for a password, also for a wrong one
        why = f"{why.rstrip('.')}. The password is wrong, or none is saved."
    raise VpcError("failed", why)


async def direct(rctx, argv: list[str], **more) -> None:
    """A change without a way back. It looks once more: while we were asking NetworkManager, his other device may have
    begun a change, and this would save what that one only tries."""
    settled(rctx)
    await call(rctx, argv, **more)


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


async def _ways(rctx) -> tuple[dict[str, nmcli.Port], set[str]]:
    """The ports, and the names of those that a default route goes out of."""
    there = await ports(rctx)
    return there, set().union(*[nmcli.routed(await out(rctx, argv)) for argv in nmcli.ROUTES])


async def only_wifi(rctx) -> bool:
    """Whether nothing but Wi-Fi leads out. When nobody can tell, it is so."""
    there, routed = await _ways(rctx)
    return all(there[name].type == "wifi" for name in routed if name in there
               and there[name].type in nmcli.REAL and there[name].state.startswith("connected"))


async def carries(rctx, iface: str) -> bool:
    """Whether the link may run over this port. A bridge, a bond or a tunnel that leads out does not say on which port
    it rides, so then it may, and also when nothing seems to lead out."""
    there, routed = await _ways(rctx)
    return iface in routed or not routed or any(
        name not in there or there[name].type not in nmcli.REAL for name in routed)


async def change(rctx, what: str, devices: list[str], apply, undo: list[list[str]], keep=None,
                 files: dict | None = None, new_profiles: bool = False) -> dict:
    """A `rev` change. After the checkpoint has gone back, `files` are put back and then the commands of undo run."""
    return {"change": await rctx.guard("rev", what, SECONDS, devices, apply=apply, keep=keep, new_profiles=new_profiles,
                                       undo={"files": files or {}, "run": undo})}


async def up(rctx, uuid: str, iface: str = "") -> None:
    await call(rctx, ["nmcli", "-w", "30", "connection", "up", "uuid", uuid, *(["ifname", iface] if iface else [])],
               timeout=35)
