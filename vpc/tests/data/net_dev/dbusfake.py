"""A D-Bus of the test's own (a private dbus-daemon) with stand-ins for BlueZ, UDisks and a media player, so that the
code speaks the real wire protocol and reaches no radio and no disk."""
import asyncio
import contextlib
import shutil
import subprocess

from dbus_fast import Message, MessageType, Variant
from dbus_fast.aio import MessageBus

PROPERTIES = "org.freedesktop.DBus.Properties"
OBJECTS = "org.freedesktop.DBus.ObjectManager"


@contextlib.contextmanager
def private_bus():
    daemon = shutil.which("dbus-daemon")
    assert daemon, "dbus-daemon is part of every Ubuntu"
    process = subprocess.Popen([daemon, "--session", "--nofork", "--print-address=1"], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, text=True)
    try:
        yield process.stdout.readline().strip()
    finally:
        process.terminate()
        process.wait(5)
        process.stdout.close()


class Service:
    """Owns `name` and answers method calls from `objects` = {path: {interface: {name: Variant}}}."""

    def __init__(self, address: str, name: str, objects: dict, root: str = "/"):
        self.address, self.name, self.objects, self.root = address, name, objects, root
        self.calls, self.fail = [], {}

    async def __aenter__(self):
        self.bus = await MessageBus(bus_address=self.address).connect()
        self.bus.add_message_handler(self._handle)
        await self.bus.request_name(self.name)
        return self

    async def __aexit__(self, *error):
        self.bus.disconnect()

    def _handle(self, message: Message):
        asked = message.message_type == MessageType.METHOD_CALL
        if not asked or message.interface == "org.freedesktop.DBus.Introspectable":
            return None
        self.calls.append((message.path, message.member, message.body, message.sender))
        if message.member in self.fail:
            return Message.new_error(message, self.fail[message.member], "no")
        if message.interface == OBJECTS and message.path == self.root:
            return Message.new_method_return(message, "a{oa{sa{sv}}}", [self.objects])
        if message.interface == PROPERTIES and message.member == "GetAll":
            faces = self.objects.get(message.path, {})
            return Message.new_method_return(message, "a{sv}", [faces.get(message.body[0], {})])
        if message.interface == PROPERTIES and message.member == "Set":
            interface, name, value = message.body
            self.objects.setdefault(message.path, {}).setdefault(interface, {})[name] = value
            return Message.new_method_return(message)
        return self.call(message)

    def call(self, message: Message):
        return Message.new_method_return(message)


class BlueZ(Service):
    """One adapter, a mouse that is connected and a headset that is paired; `Pair` asks our agent for a confirmation."""

    def __init__(self, address: str, mouse_connected: bool = True):
        hci = "/org/bluez/hci0"
        self.hci, self.mouse, self.headset = hci, f"{hci}/dev_AA_01", f"{hci}/dev_BB_02"
        self.agents: list = []
        self.asked: list = []
        adapter = {"Powered": Variant("b", True), "Discoverable": Variant("b", False), "Pairable": Variant("b", False),
                   "Discovering": Variant("b", False)}

        def device(address_, name, icon, paired, connected):
            return {"Address": Variant("s", address_), "Alias": Variant("s", name), "Icon": Variant("s", icon),
                    "Paired": Variant("b", paired), "Trusted": Variant("b", paired),
                    "Connected": Variant("b", connected)}
        super().__init__(address, "org.bluez", {
            hci: {"org.bluez.Adapter1": adapter},
            self.mouse: {"org.bluez.Device1": device("AA:00:00:00:00:01", "<img src=x> Mouse", "input-mouse", True,
                                                     mouse_connected)},
            self.headset: {"org.bluez.Device1": device("BB:00:00:00:00:02", "Headset", "audio-headset", False, False),
                           "org.bluez.Battery1": {"Percentage": Variant("y", 80)}},
        })

    def adapter(self, name: str):
        return self.objects[self.hci]["org.bluez.Adapter1"][name].value

    async def ask_agent(self, member: str, signature: str = "", body: list | None = None):
        """As BlueZ does, on the connection that registered the agent."""
        owner = next(c[3] for c in self.calls if c[1] == "RegisterAgent")
        return await self.bus.call(Message(destination=owner, path="/org/docketrun/assist/agent",
                                           interface="org.bluez.Agent1", member=member, signature=signature,
                                           body=body or []))

    def call(self, message: Message):
        if message.member == "StartDiscovery":
            self.objects[self.hci]["org.bluez.Adapter1"]["Discovering"] = Variant("b", True)
        if message.member == "StopDiscovery":
            self.objects[self.hci]["org.bluez.Adapter1"]["Discovering"] = Variant("b", False)
        if message.member == "Pair":
            asyncio.ensure_future(self._pair(message))
            return True                                 # answered later
        return Message.new_method_return(message)

    async def _pair(self, message: Message):
        answer = await self.bus.call(Message(
            destination=message.sender, path="/org/docketrun/assist/agent", interface="org.bluez.Agent1",
            member="RequestConfirmation", signature="ou", body=[message.path, 4711]))
        self.asked.append(answer.message_type)
        if answer.message_type == MessageType.ERROR:
            await self.bus.send(Message.new_error(message, "org.bluez.Error.AuthenticationRejected", "rejected"))
        else:
            await self.bus.send(Message.new_method_return(message))


class Player(Service):
    def __init__(self, address: str, name: str = "org.mpris.MediaPlayer2.test"):
        metadata = {"xesam:title": Variant("s", "<b>Song</b>"), "xesam:artist": Variant("as", ["A", "B"]),
                    "mpris:length": Variant("x", 200_000_000), "mpris:trackid": Variant("o", "/track/1")}
        super().__init__(address, name, {"/org/mpris/MediaPlayer2": {
            "org.mpris.MediaPlayer2": {"Identity": Variant("s", "Test Player")},
            "org.mpris.MediaPlayer2.Player": {
                "PlaybackStatus": Variant("s", "Playing"), "Metadata": Variant("a{sv}", metadata),
                "Position": Variant("x", 5_000_000), "Volume": Variant("d", 0.5), "CanGoNext": Variant("b", True),
                "CanGoPrevious": Variant("b", False), "CanSeek": Variant("b", True), "CanPause": Variant("b", True)}}})


def _block(node: str, drive: str, size: int = 8_000_000_000, **more) -> dict:
    values = {"Device": Variant("ay", node.encode() + b"\0"), "PreferredDevice": Variant("ay", node.encode() + b"\0"),
              "Drive": Variant("o", drive), "Id": Variant("s", "by-id-" + node.rsplit("/", 1)[-1]),
              "IdLabel": Variant("s", ""), "IdType": Variant("s", "vfat"), "Size": Variant("t", size),
              "HintSystem": Variant("b", False), "HintIgnore": Variant("b", False),
              "CryptoBackingDevice": Variant("o", "/")}
    return values | {key: Variant(kind, value) for key, (kind, value) in more.items()}


class UDisks(Service):
    """A USB stick with a mounted partition, an encrypted one that is locked, and the disk that the system runs from."""

    def __init__(self, address: str, mounted: bool = True):
        base = "/org/freedesktop/UDisks2"
        usb, nvme = f"{base}/drives/Stick", f"{base}/drives/Disk"
        places = [b"/media/mercy/STICK\0"] if mounted else []
        objects = {
            usb: {"org.freedesktop.UDisks2.Drive": {
                "ConnectionBus": Variant("s", "usb"), "Removable": Variant("b", True), "Ejectable": Variant("b", True),
                "CanPowerOff": Variant("b", True), "MediaAvailable": Variant("b", True),
                "Model": Variant("s", "Stick")}},
            nvme: {"org.freedesktop.UDisks2.Drive": {
                "ConnectionBus": Variant("s", ""), "Removable": Variant("b", False),
                "MediaAvailable": Variant("b", True), "Model": Variant("s", "Disk")}},
            f"{base}/block_devices/sda": {"org.freedesktop.UDisks2.Block": _block("/dev/sda", usb),
                                          "org.freedesktop.UDisks2.PartitionTable": {}},
            f"{base}/block_devices/sda1": {
                "org.freedesktop.UDisks2.Block": _block("/dev/sda1", usb, IdLabel=("s", "STICK")),
                "org.freedesktop.UDisks2.Partition": {},
                "org.freedesktop.UDisks2.Filesystem": {"MountPoints": Variant("aay", places)}},
            f"{base}/block_devices/sda2": {
                "org.freedesktop.UDisks2.Block": _block("/dev/sda2", usb, IdType=("s", "crypto_LUKS")),
                "org.freedesktop.UDisks2.Partition": {},
                "org.freedesktop.UDisks2.Encrypted": {"CleartextDevice": Variant("o", "/")}},
            f"{base}/block_devices/nvme0n1p2": {
                "org.freedesktop.UDisks2.Block": _block("/dev/nvme0n1p2", nvme, HintSystem=("b", True)),
                "org.freedesktop.UDisks2.Partition": {},
                "org.freedesktop.UDisks2.Filesystem": {"MountPoints": Variant("aay", [b"/\0"])}},
            f"{base}/drives/Data": {"org.freedesktop.UDisks2.Drive": {
                "ConnectionBus": Variant("s", ""), "Removable": Variant("b", False),
                "MediaAvailable": Variant("b", True), "Model": Variant("s", "Data")}},
            f"{base}/block_devices/sdb1": {                             # a second disk that only holds data
                "org.freedesktop.UDisks2.Block": _block("/dev/sdb1", f"{base}/drives/Data", HintSystem=("b", True)),
                "org.freedesktop.UDisks2.Partition": {},
                "org.freedesktop.UDisks2.Filesystem": {"MountPoints": Variant("aay", [b"/data\0"])}},
            f"{base}/block_devices/loop3": {
                "org.freedesktop.UDisks2.Block": _block("/dev/loop3", "/"),
                "org.freedesktop.UDisks2.Filesystem": {"MountPoints": Variant("aay", [])}},
        }
        super().__init__(address, "org.freedesktop.UDisks2", objects, base)
