"""The live screen. Keys and pointer go over its socket (contracts 14), not as actions."""
from . import action as a

ACTIONS = [
    a("screen.open", "U/A", "Watch a screen", "screen",
      {"monitor": "str(40)", "codecs": "list(str,8)", "maxw": "int(320..3840)", "fps": "int(1..30)",
       "kbit": "int(200..12000)", "audio": "bool", "rtc": "bool"},
      "monitor desktop remote control mouse keyboard", needs=("desktop",), log=False),
]
