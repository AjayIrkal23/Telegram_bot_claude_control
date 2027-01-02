"""The topic `bt` and the `bt.*` actions. Without an adapter (/sys/class/bluetooth) nothing is called. Every device is
looked up by its address in what BlueZ itself lists."""
import asyncio
import contextlib
import os

from dbus_fast import Variant

from ..context import VpcError
from ..network import commands
from . import bluez, bus, pairing
from .bluez import ADAPTER, DEVICE

SYS = "/sys/class/bluetooth"
VISIBLE, SEARCH = 180, 60
BACK_AFTER = 60
PAIR = 80                       # seconds; with the connection after it, below what one action may take
AGAIN, SHORT = 3, 6             # seconds: until the second Connect, and how long that one may take
NOTHING = {"present": False, "powered": False, "discoverable": False, "pairable": False, "scanning": False,
           "devices": []}


def present() -> bool:
    try:
        return any(name.startswith("hci") for name in os.listdir(SYS))
    except OSError:
        return False


async def read(ctx, args: dict) -> dict:
    if not present():
        return NOTHING
    found = await bluez.objects()
    _, adapter = bluez.adapter(found)
    devices = [bluez.row(faces) for faces in bluez.devices(found).values()]
    devices.sort(key=lambda d: (not d["connected"], not d["paired"], d["name"].lower()))
    return {"present": True, "powered": bool(adapter.get("Powered")), "discoverable": bool(adapter.get("Discoverable")),
            "pairable": bool(adapter.get("Pairable")), "scanning": bool(adapter.get("Discovering")), "devices": devices}


async def _powered(ctx, on: bool) -> None:
    if on:                                      # a soft block of the radio keeps BlueZ from switching it on
        await commands.maybe(ctx, ["rfkill", "unblock", "bluetooth"])
    path, _ = bluez.adapter(await bluez.objects())
    try:
        await bluez.put(path, ADAPTER, "Powered", Variant("b", on))
    except VpcError as error:
        raise VpcError("failed", "Bluetooth did not switch.") from error


async def restore_power(ctx, saved: dict) -> None:
    await _powered(ctx, saved["powered"])


async def power(ctx, args: dict) -> dict | None:
    """Off goes back by itself while a keyboard or a mouse hangs on it: it would cut what he types with at the PC."""
    found = await bluez.objects()
    inputs = [f for f in bluez.devices(found).values()
              if f[DEVICE].get("Connected") and f[DEVICE].get("Icon") in ("input-keyboard", "input-mouse")]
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
            with contextlib.suppress(VpcError):
                await work()                    # still under its name, so that a new window replaces it
        self.tasks[name] = ctx.app.spawn(run())

    def cancel(self, name: str) -> None:
        if task := self.tasks.pop(name, None):
            task.cancel()


WINDOW = Window()


async def _who(path: str) -> tuple[str, str]:
    device = (await bluez.objects()).get(path, {}).get(DEVICE, {})
    return device.get("Address", ""), device.get("Alias") or device.get("Address", "") or "A device"


AGENT = pairing.Agent(_who)


async def discoverable(ctx, args: dict) -> None:
    path, adapter = bluez.adapter(await bluez.objects())
    if not args["on"]:
        WINDOW.cancel("visible")
        try:
            await bluez.put(path, ADAPTER, "Discoverable", Variant("b", False))
            await bluez.put(path, ADAPTER, "Pairable", Variant("b", False))
        finally:                                # else it would go on answering in the place of the desktop's own
            if not AGENT.pairing:
                await AGENT.unregister()
        return
    if not adapter.get("Powered"):
        raise VpcError("failed", "Bluetooth is off.")
    if not AGENT.pairing:                       # a pairing that runs keeps asking the browser that began it
        AGENT.ctx = ctx
    try:
        await bluez.put(path, ADAPTER, "DiscoverableTimeout", Variant("u", VISIBLE))
        await bluez.put(path, ADAPTER, "PairableTimeout", Variant("u", VISIBLE))
        await AGENT.register(await bus.system(), default=True)      # a device may start the pairing itself
        await bluez.put(path, ADAPTER, "Pairable", Variant("b", True))
        await bluez.put(path, ADAPTER, "Discoverable", Variant("b", True))
    except VpcError:
        if not AGENT.pairing:
            await AGENT.unregister()
        raise

    async def over():
        while AGENT.open():                     # a pairing under way ends by itself, its questions within a minute
            await ctx.app.clock.sleep(5)
        await AGENT.unregister()
    WINDOW.later(ctx, "visible", VISIBLE, over)


async def scan(ctx, args: dict) -> None:
    path, adapter = bluez.adapter(await bluez.objects())
    if not args["on"]:
        WINDOW.cancel("search")
        if adapter.get("Discovering"):
            try:
                await bluez.do(path, ADAPTER, "StopDiscovery")
            except VpcError as error:           # "Failed": we have no search of our own that could stop
                if not getattr(error.__cause__, "name", "").endswith(".Failed"):
                    raise
                raise VpcError("refused", "Another program of this PC is searching, so the search goes on.") from error
        return
    if not adapter.get("Powered"):
        raise VpcError("failed", "Bluetooth is off.")
    try:
        await bluez.do(path, ADAPTER, "StartDiscovery")
    except VpcError as error:
        if error.code != "busy":                # InProgress: ours runs already, its minute starts again
            raise

    async def stop():
        with contextlib.suppress(VpcError):
            await bluez.do(path, ADAPTER, "StopDiscovery")
    WINDOW.later(ctx, "search", SEARCH, stop)


async def _give_up(path: str) -> None:
    with contextlib.suppress(VpcError):         # it was not pairing any more
        await bluez.do(path, DEVICE, "CancelPairing", timeout=5)


async def pair(ctx, args: dict) -> None:
    path, _ = bluez.find(await bluez.objects(), args["address"])
    if AGENT.pairing:
        raise VpcError("busy", "A pairing is under way already. Finish or cancel it first.")
    AGENT.pairing, AGENT.ctx = True, ctx
    try:
        await AGENT.register(await bus.system())
        try:
            await bluez.do(path, DEVICE, "Pair", timeout=PAIR)
        except (VpcError, asyncio.CancelledError) as error:
            if getattr(error, "code", "timeout") == "timeout":      # BlueZ would go on by itself
                await _give_up(path)
            raise
    finally:
        AGENT.pairing = False
        AGENT.finish(path)
    await bluez.put(path, DEVICE, "Trusted", Variant("b", True))
    try:
        await _connect_new(ctx, path)
    except VpcError as error:
        raise VpcError(error.code, f"It is paired now, but it did not connect: {error.msg}") from error


async def _connect_new(ctx, path: str) -> None:
    """Right behind Pair BlueZ may not have the sound profile yet (seen on 22.04). Not tried again after a timeout: the
    action would run out of its time."""
    try:
        await bluez.do(path, DEVICE, "Connect")
    except VpcError as error:
        if error.code == "timeout":
            raise
        await ctx.app.clock.sleep(AGAIN)
        await bluez.do(path, DEVICE, "Connect", timeout=SHORT)


async def _device(address: str) -> str:
    return bluez.find(await bluez.objects(), address)[0]


async def connect(ctx, args: dict) -> None:
    await bluez.do(await _device(args["address"]), DEVICE, "Connect")


async def disconnect(ctx, args: dict) -> None:
    await bluez.do(await _device(args["address"]), DEVICE, "Disconnect")


async def trust(ctx, args: dict) -> None:
    await bluez.put(await _device(args["address"]), DEVICE, "Trusted", Variant("b", args["on"]))


async def block(ctx, args: dict) -> None:
    await bluez.put(await _device(args["address"]), DEVICE, "Blocked", Variant("b", args["on"]))


async def forget(ctx, args: dict) -> None:
    found = await bluez.objects()
    path, _ = bluez.find(found, args["address"])
    await bluez.do(bluez.adapter(found)[0], ADAPTER, "RemoveDevice", "o", [path])


async def answer(ctx, args: dict) -> None:
    if path := AGENT.answer(args["ask"], args["ok"], args.get("value") or ""):
        await _give_up(path)


async def close() -> None:
    for name in list(WINDOW.tasks):
        WINDOW.cancel(name)
    with contextlib.suppress(VpcError, OSError):
        await AGENT.unregister()
