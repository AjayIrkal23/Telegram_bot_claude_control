"""The agent that BlueZ asks during a pairing (`org.bluez.Agent1`). Each question goes to the browser that started the
pairing (`ask`, contracts 5.4) and waits for `bt.answer`; when BlueZ gives up it says `done` and the sheet closes."""
import asyncio
import secrets

from dbus_fast import DBusError
from dbus_fast.annotations import DBusObjectPath, DBusStr, DBusUInt16, DBusUInt32
from dbus_fast.service import ServiceInterface, method

from ..context import VpcError
from . import bus

PATH = "/org/docketrun/assist/agent"
WAIT = 60
BLUEZ, MANAGER = "org.bluez", "org.bluez.AgentManager1"
REJECTED = "org.bluez.Error.Rejected"


class Agent(ServiceInterface):
    def __init__(self, who):
        """who: async (path) -> (address, name) of a device."""
        super().__init__("org.bluez.Agent1")
        self.who = who
        self.emit = None
        self.asks: dict[str, tuple[asyncio.Future | None, dict]] = {}
        self.on = None                          # the connection it is registered on

    async def register(self, connection, emit, default: bool = False) -> None:
        self.emit = emit
        if self.on is not connection:
            connection.export(PATH, self)
            await bus.call(connection, BLUEZ, "/org/bluez", MANAGER, "RegisterAgent", "os", [PATH, "KeyboardDisplay"])
            self.on = connection
        if default:
            await bus.call(connection, BLUEZ, "/org/bluez", MANAGER, "RequestDefaultAgent", "o", [PATH])

    async def unregister(self) -> None:
        self.finish()
        connection, self.on = self.on, None
        if connection is None:
            return
        try:
            await bus.call(connection, BLUEZ, "/org/bluez", MANAGER, "UnregisterAgent", "o", [PATH])
        finally:
            connection.unexport(PATH, self)

    def answer(self, ask: str, ok: bool, value: str) -> None:
        found = self.asks.get(ask)
        if not found or found[0] is None or found[0].done():
            raise VpcError("not_found", "That question is over already.")
        found[0].set_result((ok, value))

    def finish(self) -> None:
        """Every open sheet closes, and what still waits is answered no."""
        for ident, (future, message) in list(self.asks.items()):
            if future and not future.done():
                future.cancel()
            self.send(message | {"kind": "done"})
            del self.asks[ident]

    def send(self, message: dict) -> None:
        if self.emit:
            self.emit({"t": "ask", "ask": message})

    async def _ask(self, kind: str, device: str, value: str | None = None, wait: bool = True) -> str:
        address, name = await self.who(device)
        ident = "bt" + secrets.token_hex(6)
        message = {"id": ident, "kind": kind, "device": address, "name": name} | ({"value": value} if value else {})
        future = asyncio.get_running_loop().create_future() if wait else None
        self.asks[ident] = (future, message)
        self.send(message)
        if future is None:
            return ""
        try:
            ok, answered = await asyncio.wait_for(future, WAIT)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            self.send(message | {"kind": "done"})
            raise DBusError(REJECTED, "nobody answered") from None
        finally:
            self.asks.pop(ident, None)
        if not ok:
            raise DBusError(REJECTED, "refused")
        return answered

    # what BlueZ calls

    @method()
    async def RequestPinCode(self, device: DBusObjectPath) -> DBusStr:
        pin = await self._ask("pin", device)
        if not 0 < len(pin) <= 16:
            raise DBusError(REJECTED, "no pin")
        return pin

    @method()
    async def RequestPasskey(self, device: DBusObjectPath) -> DBusUInt32:
        number = await self._ask("passkey", device)
        if not number.isdigit() or int(number) > 999999:
            raise DBusError(REJECTED, "no number")
        return int(number)

    @method()
    async def DisplayPinCode(self, device: DBusObjectPath, pincode: DBusStr):
        await self._ask("show", device, pincode, wait=False)

    @method()
    async def DisplayPasskey(self, device: DBusObjectPath, passkey: DBusUInt32, entered: DBusUInt16):
        if not any(message["kind"] == "show" for _, message in self.asks.values()):       # one sheet, not one per key
            await self._ask("show", device, f"{passkey:06d}", wait=False)

    @method()
    async def RequestConfirmation(self, device: DBusObjectPath, passkey: DBusUInt32):
        await self._ask("confirm", device, f"{passkey:06d}")

    @method()
    async def RequestAuthorization(self, device: DBusObjectPath):
        await self._ask("authorize", device)

    @method()
    async def AuthorizeService(self, device: DBusObjectPath, uuid: DBusStr):
        await self._ask("authorize", device)

    @method()
    def Cancel(self):
        self.finish()

    @method()
    def Release(self):
        self.on = None
        self.finish()
