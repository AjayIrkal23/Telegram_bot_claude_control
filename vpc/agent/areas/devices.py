"""Bluetooth, sound, media, printers, cameras and drives (contracts 10.3, 10.4). The work stands in vpc/agent/devices;
here is only the table. `drive.unlock` is vpc-root's (P3)."""
from .. import env as programs
from ..context import Topic, VpcError
from ..devices import bluetooth, bus, camera, drives, media, printers, sound
from ..devices.onchange import on_change

HANDLERS = {
    "bt.power": bluetooth.power, "bt.discoverable": bluetooth.discoverable, "bt.scan": bluetooth.scan,
    "bt.pair": bluetooth.pair, "bt.connect": bluetooth.connect, "bt.disconnect": bluetooth.disconnect,
    "bt.trust": bluetooth.trust, "bt.block": bluetooth.block, "bt.forget": bluetooth.forget,
    "bt.answer": bluetooth.answer,
    "sound.volume": sound.volume, "sound.mute": sound.mute, "sound.balance": sound.set_balance,
    "sound.default": sound.default, "sound.port": sound.port, "sound.profile": sound.profile,
    "sound.move": sound.move, "sound.test": sound.test, "sound.overamp": sound.set_overamp,
    "media.do": media.do,
    "print.pause": printers.pause, "print.resume": printers.resume, "print.cancel": printers.cancel,
    "print.testpage": printers.testpage, "print.file": printers.print_file, "print.default": printers.make_default,
    "print.remove": printers.remove,
    "cam.snapshot": camera.snapshot,
    "drive.mount": drives.mount, "drive.unmount": drives.unmount, "drive.eject": drives.eject,
    "drive.poweroff": drives.poweroff,
}
TOPICS = {                      # bt, sound and drives are sent on change; the figure is how often the PC looks
    "bt": Topic(2, on_change(bluetooth.read, 2)), "sound": Topic(1, on_change(sound.read, 1)),
    "media": Topic(2, media.read), "printers": Topic(5, printers.read), "cameras": Topic(None, camera.cameras),
    "drives": Topic(3, on_change(drives.read, 3)),
}


async def teardown(app) -> None:
    await bluetooth.close()
    bus.close()


async def caps(ctx) -> dict:
    try:
        output = await sound.has_output()
    except VpcError:                    # no sound server at all
        output = False
    return {"bluetooth": await programs.in_thread(bluetooth.present), "sound_out": output,
            "camera": bool(await programs.in_thread(camera.devices))}
