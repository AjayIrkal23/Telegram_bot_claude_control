"""net.vpn.* and net.warp. A VPN takes over the whole way out, so up, down and import go back unless he keeps them."""
import os
import re
import shutil
import tempfile

from vpc.common.protocol import VpcError, unb64u

from . import nm, nmcli, putback
from .common import last, out

FILE_MAX = 256 * 1024
WARP = ["warp-cli", "--accept-tos"]


async def _switch(rctx, args: dict, on: bool) -> dict:
    nm.settled(rctx)
    target = await nm.profile(rctx, args["uuid"], nmcli.VPN)
    if target.active == on:
        raise VpcError("refused", f"{target.name} is {'on' if on else 'off'} already.")
    word, before = ("up", "down") if on else ("down", "up")

    async def apply() -> None:
        await nm.call(rctx, ["nmcli", "-w", "30", "connection", word, "uuid", target.uuid], timeout=35)
    return await nm.change(rctx, f"VPN {target.name} {'on' if on else 'off'}", [], apply,
                           [nm.back("vpn", target.uuid, before)])


async def up(rctx, args: dict, secret: dict) -> dict:
    return await _switch(rctx, args, True)


async def down(rctx, args: dict, secret: dict) -> dict:
    return await _switch(rctx, args, False)


async def _import(rctx, kind: str, name: str, data: bytes) -> str:
    """The file lies in memory, in a folder of root, for as long as nmcli reads it. nmcli takes the name of the
    connection from the name of the file. Returns that folder, which is gone then."""
    folder = tempfile.mkdtemp(prefix="import-", dir=rctx.config.run_dir)
    try:
        path = f"{folder}/{name}.{'conf' if kind == 'wireguard' else 'ovpn'}"
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(data)
        rc, _, err = await rctx.run(["nmcli", "connection", "import", "--temporary", "type", kind, "file", path])
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if rc != 0:                                     # never its own words: they may repeat a key out of the file
        raise VpcError("failed", f"NetworkManager's part for OpenVPN is not installed on {rctx.config.pc}."
                       if "VPN plugin" in err else "NetworkManager cannot read that file.")
    return folder


async def _whole(rctx, uuid: str, folder: str) -> None:
    """An OpenVPN file may name others that lie beside it, such as ca.crt. They did not come along, and the plugin has
    written down that they are in our folder."""
    data = (await nm.values(rctx, uuid, ["vpn.data"]))["vpn.data"]
    if others := sorted(set(re.findall(rf"{re.escape(folder)}/([^,/]+)", data))):
        raise VpcError("failed", f"That file needs others that did not come with it: {last(', '.join(others), '')}. "
                                 "Use one that holds its keys itself.")


async def import_(rctx, args: dict, secret: dict) -> dict:
    """Off at first: WireGuard comes up as soon as it is there, so the way back is armed before, and he switches the
    new one on himself."""
    nm.settled(rctx)
    kind, name = args["kind"], args["name"]
    if not putback.IMPORTED.fullmatch(name) or (kind == "wireguard" and len(name) > 15):
        raise VpcError("bad_args", "The name has letters, digits, . _ and -, for WireGuard at most 15.")
    try:
        data = unb64u(secret.get("file", ""))
    except ValueError:
        data = b""
    if not 0 < len(data) <= FILE_MAX:
        raise VpcError("bad_args", "The file is empty, or larger than 256 KiB.")
    if any(found.name == name for found in (await nm.profiles(rctx)).values()) or putback.certificates(name):
        raise VpcError("refused", f"There is a connection {name} already. Choose another name.")

    async def mine() -> nmcli.Profile:
        for found in (await nm.profiles(rctx)).values():
            if found.name == name and found.type in nmcli.VPN:
                return found
        raise VpcError("failed", "NetworkManager did not take that file.")

    async def apply() -> None:
        folder = await _import(rctx, kind, name, data)
        made = await mine()
        if kind == "openvpn":
            await _whole(rctx, made.uuid, folder)
        await nm.call(rctx, ["nmcli", "connection", "modify", "--temporary", "uuid", made.uuid,
                             "connection.autoconnect", "no"])
        if (await mine()).active:
            await nm.call(rctx, ["nmcli", "-w", "15", "connection", "down", "uuid", made.uuid])

    async def keep() -> None:
        await nm.call(rctx, ["nmcli", "connection", "modify", "uuid", (await mine()).uuid,
                             "connection.autoconnect", "no"])
    return await nm.change(rctx, f"The new VPN {name}", [], apply, [nm.back("gone", name)], keep=keep)


async def delete(rctx, args: dict, secret: dict) -> None:
    nm.settled(rctx)
    target = await nm.profile(rctx, args["uuid"], nmcli.VPN)
    if target.active:                               # to delete it is to switch it off, and that has a way back
        raise VpcError("refused", f"{target.name} is on. Switch it off first.")
    await nm.direct(rctx, ["nmcli", "connection", "delete", "uuid", target.uuid])
    for path in putback.certificates(target.name):  # the keys that its import left
        os.unlink(path)


async def warp(rctx, args: dict, secret: dict) -> dict:
    nm.settled(rctx)
    word, before, there = ("connect", "disconnect", "Connected") if args["on"] \
        else ("disconnect", "connect", "Disconnected")
    status = await out(rctx, [*WARP, "status"])
    if "Status update: " not in status:
        raise VpcError("failed", "WARP does not say how it is.")
    if f"Status update: {there}" in status:
        raise VpcError("refused", f"WARP is {'on' if args['on'] else 'off'} already.")

    async def apply() -> None:
        await out(rctx, [*WARP, word])
    return await nm.change(rctx, f"WARP {'on' if args['on'] else 'off'}", [], apply, [[*WARP, before]])


def clean(core) -> None:
    """What an import left that was cut together with vpc-root."""
    for path in core.config.run_dir.glob("import-*"):
        shutil.rmtree(path, ignore_errors=True)
