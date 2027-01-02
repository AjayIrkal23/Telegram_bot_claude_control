"""D-Bus with dbus-fast: one connection to the system bus and one to the session bus, made when first needed and made
again when it has broken. An error of the bus is said in the PC's words, or in the words of the caller."""
import asyncio

from dbus_fast import BusType, Message, MessageType, unpack_variants
from dbus_fast.aio import MessageBus

from ..context import VpcError

SYSTEM: str | None = None               # the address of another bus, for a test
PROPERTIES = "org.freedesktop.DBus.Properties"
MANAGER = "org.freedesktop.DBus.ObjectManager"
_open: dict[str, MessageBus] = {}
_turn: dict[str, asyncio.Lock] = {}


class BusError(VpcError):
    """`name`: the D-Bus name of the error, for a caller that can say it better."""

    def __init__(self, name: str, text: str):
        super().__init__("failed", text or name)
        self.name = name


async def _connect(key: str, **where) -> MessageBus:
    async with _turn.setdefault(key, asyncio.Lock()):
        bus = _open.get(key)
        if bus and bus.connected and bus._loop is asyncio.get_running_loop():
            return bus
        try:
            _open[key] = await asyncio.wait_for(MessageBus(**where).connect(), 5)
        except Exception as error:      # no socket, a refused login, an end in the middle of it
            raise VpcError("failed", "The bus of the PC does not answer.") from error
        return _open[key]


async def system() -> MessageBus:
    if SYSTEM:
        return await _connect("system", bus_address=SYSTEM)
    return await _connect("system", bus_type=BusType.SYSTEM)


async def session(ctx) -> MessageBus:
    address = (await ctx.env()).get("DBUS_SESSION_BUS_ADDRESS")
    if not address:
        raise VpcError("not_supported", "Nobody is logged in here.")
    return await _connect("session", bus_address=address)


def close() -> None:
    for bus in _open.values():
        try:
            bus.disconnect()
        except (OSError, RuntimeError):
            pass
    _open.clear()
    _turn.clear()


async def call(bus: MessageBus, destination: str, path: str, interface: str, member: str, signature: str = "",
               body: list | None = None, timeout: float = 20) -> list:
    message = Message(destination=destination, path=path, interface=interface, member=member, signature=signature,
                      body=body or [])
    try:
        reply = await asyncio.wait_for(bus.call(message), timeout)
    except asyncio.TimeoutError:
        raise VpcError("timeout", "That took too long.") from None
    except (OSError, EOFError) as error:       # dbus-fast says a dropped bus with EOFError, or with no reply
        raise VpcError("failed", "The bus of the PC does not answer.") from error
    if reply is None:
        raise VpcError("failed", "The bus of the PC does not answer.")
    if reply.message_type == MessageType.ERROR:
        raise BusError(reply.error_name, str(reply.body[0]) if reply.body else "")
    return unpack_variants(reply.body)


async def properties(bus, destination: str, path: str, interface: str, timeout: float = 20) -> dict:
    return (await call(bus, destination, path, PROPERTIES, "GetAll", "s", [interface], timeout))[0]


async def set_property(bus, destination: str, path: str, interface: str, name: str, value) -> None:
    """value: a dbus_fast Variant."""
    await call(bus, destination, path, PROPERTIES, "Set", "ssv", [interface, name, value])


async def managed(bus, destination: str, path: str = "/") -> dict:
    """{path: {interface: {property: value}}} of everything that a service manages."""
    return (await call(bus, destination, path, MANAGER, "GetManagedObjects"))[0]
