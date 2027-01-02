"""Whether another program holds the mouse and keyboard of a GNOME desktop: Deskflow passes them on to the laptop when
the pointer leaves the screen. Mutter then hands injected input to it too, so what he types from afar, passwords
included, would land on the laptop. The child takes them back with Super+Shift+Escape, but only when they are really
away: at any other time that Escape reaches the program in front, and ends what runs in a terminal.

Mutter only tells when it begins and ends, so the agent listens from its start."""
import asyncio

from dbus_fast import DBusError, Message, MessageType
from dbus_fast.aio import MessageBus

NAME, PATH = "org.gnome.Mutter.InputCapture", "/org/gnome/Mutter/InputCapture"
BUS = "org.freedesktop.DBus"
AGAIN = 10                                      # seconds until the next try to reach the bus
ANSWER = 5                                      # seconds that it has for each answer, the first one included


class Capture:
    def __init__(self):
        self._held: set[str] = set()            # sessions that hold it now
        self._sure = False
        self.listening = asyncio.Event()

    @property
    def state(self) -> bool | None:
        """None: it may have begun before we listened."""
        return True if self._held else False if self._sure else None

    def freed(self) -> None:
        """The child has taken mouse and keyboard back."""
        self._held.clear()
        self._sure = True

    async def watch(self, env) -> None:
        """For ever. env(): the environment of the desktop session."""
        while True:
            try:
                await self._listen((await env())["DBUS_SESSION_BUS_ADDRESS"])
            except Exception:           # no desktop, a bus that hangs or says nonsense: whatever it is, try again
                pass
            self._held.clear()
            self._sure = False
            self.listening.clear()
            await asyncio.sleep(AGAIN)

    async def _listen(self, address: str) -> None:
        bus = MessageBus(bus_address=address)
        try:
            await asyncio.wait_for(bus.connect(), ANSWER)
            bus.add_message_handler(self._heard)
            for rule in (f"type='signal',sender='{NAME}',interface='{NAME}.Session'",
                         f"type='signal',sender='{BUS}',member='NameOwnerChanged',arg0='{NAME}'"):
                await self._ask(bus, BUS, "/org/freedesktop/DBus", BUS, "AddMatch", rule)
            there = await self._ask(bus, BUS, "/org/freedesktop/DBus", BUS, "NameHasOwner", NAME)
            if not there:                       # nobody is logged in, or a GNOME before 45
                self._sure = True
            else:
                found = await self._ask(bus, NAME, PATH, f"{BUS}.Introspectable", "Introspect")
                self._sure |= '<node name="Session' not in found
            self.listening.set()
            await bus.wait_for_disconnect()
        finally:
            bus.disconnect()

    @staticmethod
    async def _ask(bus, name: str, path: str, interface: str, member: str, *args: str):
        message = Message(destination=name, path=path, interface=interface, member=member, signature="s" * len(args),
                          body=list(args))
        reply = await asyncio.wait_for(bus.call(message), ANSWER)
        if reply is None or reply.message_type != MessageType.METHOD_RETURN:
            raise DBusError("org.freedesktop.DBus.Error.Failed", f"{member} failed")
        return reply.body[0] if reply.body else None

    def _heard(self, message: Message) -> None:
        if message.message_type != MessageType.SIGNAL:
            return
        if message.member == "NameOwnerChanged" and message.body[0] == NAME:
            self.freed()                        # another GNOME Shell: whoever held them is gone
        elif message.interface == f"{NAME}.Session":
            if message.member == "Activated":
                self._held.add(message.path)
            elif message.member in ("Deactivated", "Disabled", "Closed"):
                self._held.discard(message.path)
            else:
                return
            self._sure = True
