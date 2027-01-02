"""The agent that BlueZ asks during a pairing (`org.bluez.Agent1`). Each question goes to the browser that started the
pairing (`ask`, contracts 5.4) and waits for `bt.answer`; when BlueZ gives up it says `done` and the sheet closes. He
often leaves the app in between, to look at the Bluetooth settings of the phone: the question follows his device."""
import asyncio
import secrets

from dbus_fast import DBusError
from dbus_fast.annotations import DBusObjectPath, DBusStr, DBusUInt16, DBusUInt32
from dbus_fast.service import ServiceInterface, method

from ..context import Ctx, VpcError
from . import bus

PATH = "/org/docketrun/assist/agent"
WAIT = 60
LOOK = 0.5                      # seconds between two looks where the open sheets stand
BLUEZ, MANAGER = "org.bluez", "org.bluez.AgentManager1"
REJECTED = "org.bluez.Error.Rejected"


class Agent(ServiceInterface):
    def __init__(self, who):
        """who: async (path) -> (address, name) of a device."""
        super().__init__("org.bluez.Agent1")
        self.who = who
        self.ctx: Ctx | None = None             # of the browser that is asked, set before anything can ask
        self.following: asyncio.Task | None = None
        self.asks: dict[str, tuple[asyncio.Future | None, dict, str]] = {}     # the future, the sheet, the device
        self.on = None                          # the connection it is exported on
        self.pairing = False                    # a pairing that we began runs

    async def register(self, connection, default: bool = False) -> None:
        """Said to BlueZ each time: one that was restarted has forgotten us."""
        if self.on is not connection:
            connection.export(PATH, self)
            self.on = connection
        try:
            await bus.call(connection, BLUEZ, "/org/bluez", MANAGER, "RegisterAgent", "os", [PATH, "KeyboardDisplay"])
        except bus.BusError as error:
            if not error.name.endswith(".AlreadyExists"):
                raise
        if default:
            await bus.call(connection, BLUEZ, "/org/bluez", MANAGER, "RequestDefaultAgent", "o", [PATH])

    async def unregister(self) -> None:
        self.finish()
        connection, self.on = self.on, None
        if connection is None:
            return
        try:
            await bus.call(connection, BLUEZ, "/org/bluez", MANAGER, "UnregisterAgent", "o", [PATH])
        except VpcError:
            pass                                # a BlueZ that was restarted does not know it any more
        finally:
            connection.unexport(PATH, self)

    def open(self) -> bool:
        """A pairing of ours runs, or a question still waits."""
        return self.pairing or any(future and not future.done() for future, _, _ in self.asks.values())

    def answer(self, ask: str, ok: bool, value: str) -> str | None:
        """The device whose pairing has to be stopped: Cancel on a number that was only shown."""
        future, message, device = self.asks.get(ask) or (None, None, None)
        if message and future is None:
            self.send(message | {"kind": "done"})
            del self.asks[ask]
            return None if ok else device
        if not future or future.done():
            raise VpcError("not_found", "That question is over already.")
        future.set_result((ok, value))
        return None

    def finish(self, device: str | None = None) -> None:
        """The open sheets close, all or those of one device, and what still waits is answered no."""
        for ident, (future, message, path) in list(self.asks.items()):
            if device not in (None, path):
                continue
            if future and not future.done():
                future.cancel()
            self.send(message | {"kind": "done"})
            del self.asks[ident]

    def _where(self) -> tuple | None:
        """(the connection that shows the sheets, is it unlocked), or None while nobody could see them. A device that
        lost its connection comes back with another one, and a lock puts every sheet away."""
        began = self.ctx.session
        if began is None:                       # nobody's browser
            return None, True
        for session in (began, *self.ctx.app.sessions.values()):
            if session.device["id"] == began.device["id"] and session.ready and (
                    session.unlocked or not session.needs_unlock("L")):
                if session is not began:
                    self.ctx = Ctx(self.ctx.app, session)
                return session, session.unlocked
        return None

    async def _follow(self, at: tuple | None) -> None:
        while self.asks:
            await asyncio.sleep(LOOK)
            now = self._where()
            if now and now != at:
                for _, message, _ in self.asks.values():
                    self.send(message)
            at = now

    def send(self, message: dict) -> None:
        if self._where():
            self.ctx.emit({"t": "ask", "ask": message})

    async def _ask(self, kind: str, device: str, value: str | None = None, wait: bool = True) -> str:
        address, name = await self.who(device)
        ident = "bt" + secrets.token_hex(6)
        message = {"id": ident, "kind": kind, "device": address, "name": name} | ({"value": value} if value else {})
        future = asyncio.get_running_loop().create_future() if wait else None
        self.asks[ident] = (future, message, device)
        self.send(message)
        if not self.following or self.following.done():
            self.following = self.ctx.app.spawn(self._follow(self._where()))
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

    async def _show(self, device: str, value: str) -> None:
        """One sheet for a device, not one for every key that is typed on it."""
        if not any(m["kind"] == "show" and p == device for _, m, p in self.asks.values()):
            await self._ask("show", device, value, wait=False)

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
        if not number.isdecimal() or int(number) > 999999:
            raise DBusError(REJECTED, "no number")
        return int(number)

    @method()
    async def DisplayPinCode(self, device: DBusObjectPath, pincode: DBusStr):
        await self._show(device, pincode)

    @method()
    async def DisplayPasskey(self, device: DBusObjectPath, passkey: DBusUInt32, entered: DBusUInt16):
        await self._show(device, f"{passkey:06d}")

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
        self.finish()
