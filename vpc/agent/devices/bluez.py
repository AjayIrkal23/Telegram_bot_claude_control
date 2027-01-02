"""BlueZ on the system bus: its names, what it lists, and one call or change with its errors in plain words. A PC may
have two adapters: the first one is meant everywhere, with its devices."""
import re

from dbus_fast import Variant

from ..context import VpcError
from . import bus

BLUEZ = "org.bluez"
ADAPTER, DEVICE, BATTERY = "org.bluez.Adapter1", "org.bluez.Device1", "org.bluez.Battery1"
SAID = {"AuthenticationFailed": "The device refused the pairing.",
        "AuthenticationCanceled": "The pairing was cancelled.",
        "AuthenticationRejected": "The pairing was refused.",
        "AuthenticationTimeout": "The device did not answer in time.",
        "ConnectionAttemptFailed": "The device did not answer. Is it on and near?",
        "AlreadyExists": "It is paired already.",
        "InProgress": "The PC is busy with this device already.", "NotReady": "Bluetooth is off."}
# Every connection that fails is a plain "Failed"; why stands behind it, in BlueZ's codes ("br-connection-page-timeout",
# its src/error.c) or in the kernel's words ("Host is down"), by its version. The first that fits.
FAILED = {r"not-powered|Not Powered": SAID["NotReady"],
          r"-busy|in progress": SAID["InProgress"],
          r"already-connected": "It is connected already.",
          r"key-missing": "The device has forgotten this PC. Forget it here, then pair it again.",
          r"profile-unavailable|not-supported|not available|not supported": "This PC cannot use what the device has.",
          r"refused|by-remote|reset by peer": "The device refused the connection. Another phone or PC may be using it.",
          r"timeout|by-local|Host is down|timed out|No route": SAID["ConnectionAttemptFailed"]}


def _said(error: bus.BusError) -> VpcError:
    kind = error.name.rsplit(".", 1)[-1]
    text = SAID.get(kind) or next((said for why, said in FAILED.items() if re.search(why, error.msg)), error.msg)
    return VpcError("busy" if text == SAID["InProgress"] else "failed", text)


async def objects() -> dict:
    try:
        return await bus.managed(await bus.system(), BLUEZ)
    except bus.BusError as error:
        raise VpcError("failed", "Bluetooth does not answer.") from error


def adapter(found: dict) -> tuple[str, dict]:
    for path, faces in sorted(found.items()):
        if ADAPTER in faces:
            return path, faces[ADAPTER]
    raise VpcError("not_supported", "There is no Bluetooth adapter.")


def devices(found: dict) -> dict[str, dict]:
    ours = adapter(found)[0] + "/"
    return {path: faces for path, faces in found.items() if DEVICE in faces and path.startswith(ours)}


def find(found: dict, address: str) -> tuple[str, dict]:
    for path, faces in devices(found).items():
        if faces[DEVICE].get("Address", "").upper() == address.upper():
            return path, faces
    raise VpcError("not_found", "That device is not known here any more.")


def row(faces: dict) -> dict:
    device = faces[DEVICE]
    return {"address": device.get("Address", ""), "name": device.get("Alias") or device.get("Address", ""),
            "icon": device.get("Icon", ""), "paired": bool(device.get("Paired")),
            "trusted": bool(device.get("Trusted")), "blocked": bool(device.get("Blocked")),
            "connected": bool(device.get("Connected")),
            "rssi": device.get("RSSI"), "battery": (faces.get(BATTERY) or {}).get("Percentage")}


async def put(path: str, interface: str, name: str, value: Variant) -> None:
    try:
        await bus.set_property(await bus.system(), BLUEZ, path, interface, name, value)
    except bus.BusError as error:
        raise _said(error) from error


async def do(path: str, interface: str, member: str, signature: str = "", body: list | None = None,
             timeout: float = 30) -> None:
    try:
        await bus.call(await bus.system(), BLUEZ, path, interface, member, signature, body, timeout)
    except bus.BusError as error:
        raise _said(error) from error
