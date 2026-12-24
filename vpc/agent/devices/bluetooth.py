"""The topic `bt` and the `bt.*` actions, with BlueZ on the system bus. Without an adapter (/sys/class/bluetooth)
nothing is called. Every device is looked up by its address in what BlueZ itself lists."""
import asyncio
import contextlib
import os

from dbus_fast import Variant

from ..context import VpcError
from ..network import commands
from . import bus, pairing

SYS = "/sys/class/bluetooth"
BLUEZ = "org.bluez"
ADAPTER, DEVICE, BATTERY = "org.bluez.Adapter1", "org.bluez.Device1", "org.bluez.Battery1"
VISIBLE, SEARCH = 180, 60
BACK_AFTER = 60
NOTHING = {"present": False, "powered": False, "discoverable": False, "pairable": False, "scanning": False,
           "devices": []}
SAID = {"AuthenticationFailed": "The device refused the pairing.",
        "AuthenticationCanceled": "The pairing was cancelled.",
        "AuthenticationRejected": "The pairing was refused.",
        "AuthenticationTimeout": "The device did not answer in time.",
        "ConnectionAttemptFailed": "The device did not answer. Is it on and near?",
        "AlreadyExists": "It is paired already.",
        "InProgress": "The PC is busy with this device already.", "NotReady": "Bluetooth is off."}


def present() -> bool:
    try:
        return any(name.startswith("hci") for name in os.listdir(SYS))
    except OSError:
        return False


async def _objects() -> dict:
    try:
        return await bus.managed(await bus.system(), BLUEZ)
    except bus.BusError as error:
        raise VpcError("failed", "Bluetooth does not answer.") from error


def _adapter(objects: dict) -> tuple[str, dict]:
    for path, faces in sorted(objects.items()):
        if ADAPTER in faces:
            return path, faces[ADAPTER]
    raise VpcError("not_supported", "There is no Bluetooth adapter.")


def _find(objects: dict, address: str) -> tuple[str, dict]:
    for path, faces in objects.items():
        if DEVICE in faces and faces[DEVICE].get("Address", "").upper() == address.upper():
            return path, faces
    raise VpcError("not_found", "That device is not known here any more.")


def _row(faces: dict) -> dict:
    device = faces[DEVICE]
    return {"address": device.get("Address", ""), "name": device.get("Alias") or device.get("Address", ""),
            "icon": device.get("Icon", ""), "paired": bool(device.get("Paired")),
            "trusted": bool(device.get("Trusted")), "blocked": bool(device.get("Blocked")),
            "connected": bool(device.get("Connected")),
            "rssi": device.get("RSSI"), "battery": (faces.get(BATTERY) or {}).get("Percentage")}


async def read(ctx, args: dict) -> dict:
    if not present():
        return NOTHING
    objects = await _objects()
    _, adapter = _adapter(objects)
    devices = [_row(faces) for faces in objects.values() if DEVICE in faces]
    devices.sort(key=lambda d: (not d["connected"], not d["paired"], d["name"].lower()))
    return {"present": True, "powered": bool(adapter.get("Powered")), "discoverable": bool(adapter.get("Discoverable")),
            "pairable": bool(adapter.get("Pairable")), "scanning": bool(adapter.get("Discovering")), "devices": devices}


async def _set(path: str, interface: str, name: str, value: Variant) -> None:
    await bus.set_property(await bus.system(), BLUEZ, path, interface, name, value)


async def _do(path: str, interface: str, member: str, signature: str = "", body: list | None = None,
              timeout: float = 30) -> None:
    try:
        await bus.call(await bus.system(), BLUEZ, path, interface, member, signature, body, timeout)
    except bus.BusError as error:
        kind = error.name.rsplit(".", 1)[-1]
        raise VpcError("busy" if kind == "InProgress" else "failed", SAID.get(kind, error.msg)) from error


async def _powered(ctx, on: bool) -> None:
    if on:                                      # a soft block of the radio keeps BlueZ from switching it on
        await ctx.run(["rfkill", "unblock", "bluetooth"], env=commands.environment())
    path, _ = _adapter(await _objects())
    try:
        await _set(path, ADAPTER, "Powered", Variant("b", on))
    except bus.BusError as error:
        raise VpcError("failed", "Bluetooth did not switch.") from error


async def restore_power(ctx, saved: dict) -> None:
    await _powered(ctx, saved["powered"])


async def power(ctx, args: dict) -> dict | None:
    """Off goes back by itself while a keyboard or a mouse hangs on it: it would cut what he types with at the PC."""
    objects = await _objects()
    inputs = [f[DEVICE] for f in objects.values()
              if f.get(DEVICE, {}).get("Connected") and f[DEVICE].get("Icon") in ("input-keyboard", "input-mouse")]
    if args["on"] or not inputs:
        await _powered(ctx, args["on"])
        return None
    return {"change": await ctx.guard("rev-a", "Bluetooth off", BACK_AFTER, lambda: {"powered": True},
                                      lambda: _powered(ctx, False), restore_power)}


class Window:
    """What runs out by itself: being visible, and the search."""

    def __init__(self):
        self.tasks: dict[str, asyncio.Task] = {}

    def later(self, ctx, name: str, seconds: float, work) -> None:
        self.cancel(name)

        async def run():
            await ctx.app.clock.sleep(seconds)
            self.tasks.pop(name, None)
            with contextlib.suppress(VpcError):
                await work()
        self.tasks[name] = ctx.app.spawn(run())

    def cancel(self, name: str) -> None:
        if task := self.tasks.pop(name, None):
            task.cancel()


WINDOW = Window()


async def _who(path: str) -> tuple[str, str]:
    faces = (await _objects()).get(path, {})
    device = faces.get(DEVICE, {})
    return device.get("Address", ""), device.get("Alias") or device.get("Address", "") or "A device"


AGENT = pairing.Agent(_who)


async def discoverable(ctx, args: dict) -> None:
    path, _ = _adapter(await _objects())
    if not args["on"]:
        WINDOW.cancel("visible")
        await _set(path, ADAPTER, "Discoverable", Variant("b", False))
        await _set(path, ADAPTER, "Pairable", Variant("b", False))
        await AGENT.unregister()
        return
    await _set(path, ADAPTER, "DiscoverableTimeout", Variant("u", VISIBLE))
    await _set(path, ADAPTER, "PairableTimeout", Variant("u", VISIBLE))
    await AGENT.register(await bus.system(), ctx.emit, default=True)        # a device may start the pairing itself
    await _set(path, ADAPTER, "Pairable", Variant("b", True))
    await _set(path, ADAPTER, "Discoverable", Variant("b", True))
    WINDOW.later(ctx, "visible", VISIBLE, AGENT.unregister)


async def scan(ctx, args: dict) -> None:
    path, adapter = _adapter(await _objects())
    if not args["on"]:
        WINDOW.cancel("search")
        if adapter.get("Discovering"):
            await _do(path, ADAPTER, "StopDiscovery")
        return
    if not adapter.get("Powered"):
        raise VpcError("failed", "Bluetooth is off.")
    await _do(path, ADAPTER, "StartDiscovery")

    async def stop():
        with contextlib.suppress(VpcError):
            await _do(path, ADAPTER, "StopDiscovery")
    WINDOW.later(ctx, "search", SEARCH, stop)


async def pair(ctx, args: dict) -> None:
    path, _ = _find(await _objects(), args["address"])
    await AGENT.register(await bus.system(), ctx.emit)
    try:
        await _do(path, DEVICE, "Pair", timeout=100)
    finally:
        AGENT.finish()
    await _set(path, DEVICE, "Trusted", Variant("b", True))
    await _do(path, DEVICE, "Connect")


async def connect(ctx, args: dict) -> None:
    await _do(_find(await _objects(), args["address"])[0], DEVICE, "Connect")


async def disconnect(ctx, args: dict) -> None:
    await _do(_find(await _objects(), args["address"])[0], DEVICE, "Disconnect")


async def trust(ctx, args: dict) -> None:
    await _set(_find(await _objects(), args["address"])[0], DEVICE, "Trusted", Variant("b", args["on"]))


async def block(ctx, args: dict) -> None:
    await _set(_find(await _objects(), args["address"])[0], DEVICE, "Blocked", Variant("b", args["on"]))


async def forget(ctx, args: dict) -> None:
    objects = await _objects()
    path, _ = _find(objects, args["address"])
    await _do(_adapter(objects)[0], ADAPTER, "RemoveDevice", "o", [path])


async def answer(ctx, args: dict) -> None:
    AGENT.answer(args["ask"], args["ok"], args.get("value") or "")


async def close() -> None:
    for name in list(WINDOW.tasks):
        WINDOW.cancel(name)
    with contextlib.suppress(VpcError, OSError):
        await AGENT.unregister()
