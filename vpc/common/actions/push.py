"""Notifications on this device (contracts 19)."""
from . import action as a

_WORDS = "push notify alerts sound quiet hours"

ACTIONS = [
    a("push.get", "L/R", "Notifications on this device", "app", words=_WORDS, log=False),
    a("push.set", "U/R", "Choose the notifications on this device", "app",
      {"kinds": "list(str,10)", "quiet": "str(11)?"}, words=_WORDS),
    a("push.off", "U/R", "Stop the notifications on this device", "app", words=_WORDS),
    a("push.test", "U/R", "Send a test notification", "app", words=_WORDS, after="Sent."),
]
