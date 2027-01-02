"""drive.unlock: opens an encrypted stick through udisks, so that the desktop sees it and can mount it."""
import json
import re

from vpc.common.protocol import VpcError

from .common import out

OBJECTS = ["busctl", "--json=short", "call", "org.freedesktop.UDisks2", "/org/freedesktop/UDisks2",
           "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"]
_FACE = "org.freedesktop.UDisks2."


def _plain(faces: dict, name: str) -> dict:
    """The properties of one interface, without the kind that busctl writes beside each."""
    return {key: value["data"] for key, value in faces.get(_FACE + name, {}).items()}


async def _locked(rctx) -> list[dict]:
    """Every encrypted part of a drive: its names, its device, and whether it may be opened from here."""
    try:
        objects = json.loads(await out(rctx, OBJECTS, timeout=20))["data"][0]
        found = []
        for path, faces in objects.items():
            if _FACE + "Encrypted" not in faces:
                continue
            block, drive_path = _plain(faces, "Block"), _plain(faces, "Block")["Drive"]
            drive = _plain(objects.get(drive_path, {}), "Drive")
            # as the agent counts it, which shows the button (agent/devices/drives.py)
            own = drive.get("Removable") or drive.get("MediaRemovable") or drive.get("ConnectionBus") == "usb"
            names = {path.rsplit("/", 1)[1], drive_path.rsplit("/", 1)[1], block["Id"], block["IdUUID"]} - {""}
            found.append({"names": names, "device": bytes(block["Device"]).rstrip(b"\0").decode(),
                          "ours": bool(own and not block["HintSystem"] and not block["HintIgnore"]),
                          "open": _plain(faces, "Encrypted")["CleartextDevice"] != "/"})
        return found
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise VpcError("failed", "The list of drives cannot be read.") from None


async def unlock(rctx, args: dict, secret: dict) -> None:
    passphrase = secret.get("passphrase")
    if not isinstance(passphrase, str) or not 0 < len(passphrase) <= 1024:
        raise VpcError("bad_args", "The passphrase is missing.")
    fitting = [part for part in await _locked(rctx) if args["id"] in part["names"]]
    if not fitting:
        raise VpcError("not_found", "There is no locked drive of that name.")
    if not all(part["ours"] for part in fitting):
        raise VpcError("refused", "That drive belongs to the system.")
    closed = [part for part in fitting if not part["open"]]
    if len(closed) != 1:
        raise VpcError("refused", "More than one part of it is locked." if closed else "It is open already.")
    device = closed[0]["device"]
    if not re.fullmatch(r"/dev/[A-Za-z0-9_/.-]+", device):
        raise VpcError("failed", "The list of drives cannot be read.")
    # as the user: a stick that root has opened, udisks lets him neither eject nor lock without the administrator. The
    # `cat` because he cannot open the pipe of root again as /dev/stdin
    user, uid = rctx.config.user, rctx.config.uid
    await out(rctx, ["/usr/sbin/runuser", "-u", user, "--", "/usr/bin/env", "-i", "PATH=/usr/bin",
                     f"XDG_RUNTIME_DIR=/run/user/{uid}", "systemd-run", "--user", "--wait", "--pipe", "--collect", "-q",
                     "sh", "-c", 'cat | udisksctl unlock --no-user-interaction --key-file=/dev/stdin --block-device="$1"',
                     "sh", device], input=passphrase, said="That is not the passphrase, or the drive cannot be read.")
