"""Bluetooth, sound, media, printers, cameras and drives."""
from . import action as a

_ADDRESS = {"address": "str(17)"}
_SINK = {"kind": "enum(sink|source)", "ref": "str(200)"}
_STREAM = {"kind": "enum(sink|source|stream)", "ref": "str(200)"}
_PRINTER = {"printer": "str(100)"}
_ID = {"id": "str(100)"}
_BT = ("bluetooth",)
_PRINT = ("printing",)

ACTIONS = [
    a("bt.power", "U/A", "Bluetooth on or off", "bluetooth", {"on": "bool"}, "wireless radio", guard="rev-a",
      ask="tap", ask_if={"on": False}, before="Turn {on} Bluetooth on {pc}?{note}", after="Bluetooth is {on}.",
      needs=_BT),
    a("bt.discoverable", "U/A", "Visible to others", "bluetooth", {"on": "bool"}, "discoverable", needs=_BT),
    a("bt.scan", "U/A", "Look for Bluetooth devices", "bluetooth", {"on": "bool"}, "scan", needs=_BT, log=False),
    a("bt.pair", "U/A", "Pair a Bluetooth device", "bluetooth", _ADDRESS, "headphones keyboard", needs=_BT),
    a("bt.connect", "U/A", "Connect a Bluetooth device", "bluetooth", _ADDRESS, "headphones speaker", needs=_BT),
    a("bt.disconnect", "U/A", "Disconnect a Bluetooth device", "bluetooth", _ADDRESS, "headphones", needs=_BT),
    a("bt.trust", "U/A", "Trust a Bluetooth device", "bluetooth", _ADDRESS | {"on": "bool"}, "allow", needs=_BT),
    a("bt.block", "U/A", "Block a Bluetooth device", "bluetooth", _ADDRESS | {"on": "bool"}, "refuse", needs=_BT),
    a("bt.forget", "U/A", "Forget a Bluetooth device", "bluetooth", _ADDRESS, "remove unpair", ask="tap",
      before="Forget {name} on {pc}?", needs=_BT),
    a("bt.answer", "U/A", "Answer a pairing question", "bluetooth",
      {"ask": "str(24)", "ok": "bool", "value": "str(16)?"}, "pin passkey", needs=_BT, log=False),
    a("sound.volume", "U/A", "Volume", "sound", _STREAM | {"value": "num(0..1.5)"}, "loud quiet", log=False),
    a("sound.mute", "U/A", "Mute", "sound", _STREAM | {"on": "bool"}, "silence microphone speaker", log=False),
    a("sound.balance", "U/A", "Balance", "sound", _SINK | {"value": "num(-1..1)"}, "left right", log=False),
    a("sound.default", "U/A", "Default speaker or microphone", "sound", _SINK, "output input", ask="tap",
      ask_if={"kind": "source"},
      before="Make {name} the microphone of {pc}? This changes the pinned one."),
    a("sound.port", "U/A", "Sound port", "sound", _SINK | {"port": "str(100)"}, "headphones line out"),
    a("sound.profile", "U/A", "Sound card profile", "sound", {"card": "str(200)", "profile": "str(100)"},
      "hdmi stereo"),
    a("sound.move", "U/A", "Play a program elsewhere", "sound", {"stream": "int", "sink": "str(200)"}, "output"),
    a("sound.test", "U/A", "Test tone", "sound", {"ref": "str(200)", "side": "enum(left|right|both)"}, "beep",
      needs=("sound_out",), log=False),
    a("sound.overamp", "U/A", "Louder than 100 %", "sound", {"on": "bool"}, "amplify boost"),
    a("media.do", "U/A", "Media keys", "media",
      {"player": "str(200)", "op": "enum(playpause|next|previous|stop|seek|volume)", "value": "num?"},
      "play pause music video", log=False),
    a("print.pause", "U/A", "Pause a printer", "printers", _PRINTER, "print queue", needs=_PRINT),
    a("print.resume", "U/A", "Resume a printer", "printers", _PRINTER, "print queue", needs=_PRINT),
    a("print.cancel", "U/A", "Cancel a print job", "printers", {"job": "str(100)"}, "queue", ask="tap",
      before="Cancel this print job on {pc}?", needs=_PRINT),
    a("print.testpage", "U/A", "Print a test page", "printers", _PRINTER, "paper", ask="tap",
      before="Print a test page on {printer} from {pc}?", needs=_PRINT),
    a("print.file", "U/A", "Print a file", "printers", _PRINTER | {"path": "path"}, "paper document", needs=_PRINT),
    a("print.default", "U/A", "Default printer", "printers", _PRINTER, "paper", ask="tap",
      before="Make {printer} the default printer of {pc}?", needs=_PRINT),
    a("print.remove", "U/A", "Remove a printer", "printers", _PRINTER, "delete", ask="hold",
      before="Remove {printer} from {pc}? A new printer is added in a window on the PC.", needs=_PRINT),
    a("cam.snapshot", "U/A", "Take a picture", "cameras", _ID, "webcam photo", needs=("camera",), log=False),
    a("drive.mount", "U/A", "Open a drive", "drives", _ID, "usb disk mount"),
    a("drive.unmount", "U/A", "Close a drive", "drives", _ID, "usb disk unmount"),
    a("drive.eject", "U/A", "Eject a drive", "drives", _ID, "usb disc", ask="tap",
      before="Eject {name} from {pc}?"),
    a("drive.poweroff", "U/A", "Power off a drive", "drives", _ID, "usb remove safely", ask="tap",
      before="Power off {name} on {pc}?"),
    a("drive.unlock", "R/R", "Unlock an encrypted drive", "drives", _ID, "luks passphrase"),
]
