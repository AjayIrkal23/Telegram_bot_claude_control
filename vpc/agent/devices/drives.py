"""The topic `drives` and mount, unmount, eject and power off, with UDisks. Every drive and partition is listed; only
what is removable or on USB, holds something and is not part of the system can be acted on, and the PC checks that again
for every action. Unlocking an encrypted one is vpc-root's (`drive.unlock`)."""
from dbus_fast import Variant

from ..context import VpcError
from ..network import commands
from . import bus

UDISKS = "org.freedesktop.UDisks2"
ROOT = "/org/freedesktop/UDisks2"
BLOCK, FILESYSTEM, ENCRYPTED = f"{UDISKS}.Block", f"{UDISKS}.Filesystem", f"{UDISKS}.Encrypted"
PARTITION, TABLE, DRIVE = f"{UDISKS}.Partition", f"{UDISKS}.PartitionTable", f"{UDISKS}.Drive"
VIRTUAL = ("loop", "ram", "zram")
SYSTEM_PLACES = ("/", "/boot", "/boot/efi", "/home", "/usr", "/var")


def _text(value) -> str:
    return bytes(value or b"").rstrip(b"\0").decode("utf-8", "replace")


async def objects() -> dict:
    try:
        return await bus.managed(await bus.system(), UDISKS, ROOT)
    except bus.BusError as error:
        raise VpcError("failed", "The list of drives cannot be read.") from error


def listed(found: dict) -> list[dict]:
    """One row for every partition or disk that can hold files. `_drive`: the object of its drive."""
    rows = []
    for path, faces in found.items():
        block = faces.get(BLOCK)
        tail = path.rsplit("/", 1)[-1]
        if not block or tail.startswith(VIRTUAL):
            continue
        places = [_text(p) for p in faces.get(FILESYSTEM, {}).get("MountPoints", [])]
        hidden = bool(block.get("HintIgnore"))          # the EFI partition: shown while it is mounted, never acted on
        if hidden and not places:
            continue
        backing = block.get("CryptoBackingDevice", "/")
        origin = found.get(backing, {}).get(BLOCK, block) if backing != "/" else block
        drive_path = origin.get("Drive", "/")
        drive = found.get(drive_path, {}).get(DRIVE, {})
        own = drive_path != "/" and bool(drive.get("Removable") or drive.get("MediaRemovable")
                                        or drive.get("ConnectionBus") == "usb")
        media = bool(drive.get("MediaAvailable", True)) and block.get("Size", 0) > 0
        encrypted, files = faces.get(ENCRYPTED), faces.get(FILESYSTEM)
        blank = own and media and TABLE not in faces and PARTITION not in faces        # a stick with nothing on it
        if not (files or encrypted or blank):
            continue
        node = _text(block.get("PreferredDevice") or block.get("Device")).rsplit("/", 1)[-1]
        name = block.get("IdLabel") or " ".join(p for p in (drive.get("Model"), node) if p)
        ident = block.get("Id") or tail
        rows.append({"id": ident if len(ident) <= 100 else tail, "name": name,
                     "bus": drive.get("ConnectionBus") or ("nvme" if tail.startswith("nvme") else ""),
                     "size": block.get("Size", 0), "fs": block.get("IdType", ""),
                     "mounted_at": places[0] if places else None, "removable": own and media,
                     "ejectable": bool(drive.get("Ejectable")), "poweroff": bool(drive.get("CanPowerOff")),
                     "locked": bool(encrypted) and encrypted.get("CleartextDevice", "/") == "/",
                     "system": bool(block.get("HintSystem")) or hidden, "device": _text(block.get("Device")),
                     "_drive": drive_path, "_tail": tail, "_whole": PARTITION not in faces})
    return sorted(rows, key=lambda r: (not r["removable"], r["system"], r["device"]))


async def read(ctx, args: dict) -> dict:
    return {"rows": [{k: v for k, v in row.items() if not k.startswith("_")} for row in listed(await objects())]}


async def _ours(ident: str) -> tuple[dict, list[dict], dict]:
    """(the row, every row of its drive, the objects) for something that may be acted on."""
    found = await objects()
    rows = listed(found)
    row = next((r for r in rows if ident in (r["id"], r["_tail"])), None)
    if not row:
        raise VpcError("not_found", "That drive is not there any more.")
    mates = [r for r in rows if r["_drive"] == row["_drive"]]
    if not row["removable"] or row["system"] or any(r["mounted_at"] in SYSTEM_PLACES for r in mates):
        raise VpcError("refused", "That drive belongs to the system.")
    return row, mates, found


async def _udisksctl(ctx, verb: str, device: str, where: str | None = None) -> None:
    """In a unit of the user's own: a service of the system would be asked for a password."""
    env = commands.environment(await ctx.env())
    argv = ["systemd-run", "--user", "--wait", "--pipe", "--collect", "-q", "udisksctl", verb, "--no-user-interaction",
            "-b", device]
    rc, out, err = await ctx.run(argv, timeout=60, env=env)
    if not rc:
        return
    said = (err or out).strip().splitlines()[-1:] or [f"udisksctl {verb} did not work."]
    if where and "busy" in said[0].lower():
        _, held, _ = await ctx.run(["lsof", "-Fc", "+f", "--", where], timeout=15, env=env)
        names = sorted({line[1:] for line in held.splitlines() if line.startswith("c")})
        raise VpcError("failed", f"It is still in use{' by ' + ', '.join(names[:5]) if names else ''}.")
    raise VpcError("failed", said[0].rsplit(": ", 1)[-1][:200])


async def mount(ctx, args: dict) -> None:
    row, _, _ = await _ours(args["id"])
    if row["mounted_at"]:
        raise VpcError("refused", "It is open already.")
    await _udisksctl(ctx, "mount", row["device"])


async def unmount(ctx, args: dict) -> None:
    row, _, _ = await _ours(args["id"])
    if not row["mounted_at"]:
        raise VpcError("refused", "It is closed already.")
    await _udisksctl(ctx, "unmount", row["device"], row["mounted_at"])


async def _close_all(ctx, mates: list[dict]) -> None:
    for one in mates:
        if one["mounted_at"]:
            await _udisksctl(ctx, "unmount", one["device"], one["mounted_at"])


async def eject(ctx, args: dict) -> None:
    row, mates, _ = await _ours(args["id"])
    if not row["ejectable"]:
        raise VpcError("not_supported", "This drive cannot be ejected. Power it off instead.")
    await _close_all(ctx, mates)
    try:
        await bus.call(await bus.system(), UDISKS, row["_drive"], DRIVE, "Eject", "a{sv}",
                       [{"auth.no_user_interaction": Variant("b", True)}], timeout=40)
    except bus.BusError as error:
        raise VpcError("failed", "The drive did not come out.") from error


async def poweroff(ctx, args: dict) -> None:
    row, mates, found = await _ours(args["id"])
    if not row["poweroff"]:
        raise VpcError("not_supported", "This drive cannot be switched off.")
    await _close_all(ctx, mates)
    whole = next((_text(f[BLOCK].get("Device")) for f in found.values()
                  if BLOCK in f and f[BLOCK].get("Drive") == row["_drive"] and PARTITION not in f), row["device"])
    await _udisksctl(ctx, "power-off", whole)
