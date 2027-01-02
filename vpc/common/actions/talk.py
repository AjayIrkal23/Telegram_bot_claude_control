"""Talking with the people at a PC (contracts 14.6). The voice goes over the socket that `talk.open` gives a ticket for."""
from . import action as a

ACTIONS = [
    a("talk.open", "U/A", "Talk with the room", "sound", {"name": "str(40)?", "rtc": "bool", "again": "bool?"},
      "intercom call microphone speaker listen", needs=("talk",), log=False),         # it has lines of its own
    a("talk.devices", "U/A", "Devices for talking", "sound", {"mic": "str(255)?", "speaker": "str(255)?"},
      "intercom call microphone speaker", needs=("talk",)),
]
