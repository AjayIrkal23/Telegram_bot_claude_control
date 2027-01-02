"""udisks' objects as busctl prints them. The disk is mercy's own (its serial number changed); neither PC had a stick in
it, so the two sticks are put together from the same properties."""

import json

GET = ["busctl", "--json=short", "call", "org.freedesktop.UDisks2", "/org/freedesktop/UDisks2"]
ROOT = "/org/freedesktop/UDisks2"


def _value(kind, data) -> dict:
    return {"type": kind, "data": data}


def _block(device, drive, system, uuid="", more=()) -> dict:
    return {
        "org.freedesktop.UDisks2.Block": {
            "Device": _value("ay", [*device.encode(), 0]),
            "Drive": _value("o", f"{ROOT}/drives/{drive}" if drive else "/"),
            "HintSystem": _value("b", system),
            "HintIgnore": _value("b", False),
            "Id": _value("s", f"by-uuid-{uuid}" if uuid else ""),
            "IdUUID": _value("s", uuid),
            "IdUsage": _value("s", "crypto" if more else "filesystem"),
        },
        "org.freedesktop.UDisks2.Partition": {},
        **dict(more),
    }


def _drive(bus, removable, media=True, media_removable=False) -> dict:
    return {
        "org.freedesktop.UDisks2.Drive": {
            "ConnectionBus": _value("s", bus),
            "Removable": _value("b", removable),
            "MediaRemovable": _value("b", media_removable),
            "MediaAvailable": _value("b", media),
        }
    }


def _locked(cleartext="/") -> dict:
    return {"org.freedesktop.UDisks2.Encrypted": {"CleartextDevice": _value("o", cleartext)}}


DISK, STICK, OPEN = "Predator_SSD_GM7_512GB_X", "Kingston_DataTraveler_1", "SanDisk_Ultra_2"
CARD = "SD64G_0x1234"  # a card in a built-in reader: the drive stays, what it holds comes out
OBJECTS = {
    f"{ROOT}/drives/{CARD}": _drive("sdio", False, media_removable=True),
    f"{ROOT}/block_devices/mmcblk0p1": _block("/dev/mmcblk0p1", CARD, False, "dddd-4", _locked()),
    f"{ROOT}/Manager": {"org.freedesktop.UDisks2.Manager": {}},
    f"{ROOT}/drives/{DISK}": _drive("", False),
    f"{ROOT}/block_devices/nvme0n1p3": _block("/dev/nvme0n1p3", DISK, True, "sys-1", _locked()),
    f"{ROOT}/drives/{STICK}": _drive("usb", True),
    f"{ROOT}/block_devices/sda1": _block("/dev/sda1", STICK, False, "aaaa-1"),
    f"{ROOT}/block_devices/sda2": _block("/dev/sda2", STICK, False, "bbbb-2", _locked()),
    f"{ROOT}/drives/{OPEN}": _drive("usb", True),
    f"{ROOT}/block_devices/sdb1": _block("/dev/sdb1", OPEN, False, "cccc-3", _locked(f"{ROOT}/block_devices/dm_2d7")),
}
ANSWER = {"argv": GET, "out": json.dumps(_value("a{oa{sa{sv}}}", [OBJECTS]))}

# mercy, `snap connections firefox`
SNAP = """Interface                 Plug                              Slot                            Notes
alsa                      firefox:alsa                      -                               -
audio-playback            firefox:audio-playback            :audio-playback                 -
camera                    firefox:camera                    :camera                         -
content[gnome-core26]     firefox:gnome-core26              gnome-core26:gnome-core26       -
mpris                     -                                 firefox:mpris                   -
"""
