"""The main loop, on which everything of the child happens. GLib throws a timer or a watch away when its Python function
raises, and with it the release of held keys or the ear for the agent. So every call goes through here."""
import sys
import traceback

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib  # noqa: E402

READABLE = GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR


def tried(call, *args):
    """What call() answers; what it raises goes to the journal and stops nothing."""
    try:
        return call(*args)
    except Exception:
        traceback.print_exc()


def note(what: str, message) -> None:
    """An error of GStreamer, for the journal. It names elements and formats, never what is on the screen."""
    print(f"vpc-screen: {what}: {message.parse_error()[0].message}", file=sys.stderr, flush=True)


def soon(call, *args) -> None:
    """From any thread: before everything else that waits."""
    GLib.idle_add(lambda: bool(tried(call, *args) and False), priority=GLib.PRIORITY_HIGH)


def later(seconds: float, call) -> None:
    GLib.timeout_add(max(1, round(seconds * 1000)), lambda: bool(tried(call) and False), priority=GLib.PRIORITY_HIGH)


def every(seconds: float, call) -> None:
    """Until call() answers False."""
    GLib.timeout_add(round(seconds * 1000), lambda: tried(call) is not False)


def readable(fd: int, call) -> None:
    """call() whenever there is something to read, until it answers False."""
    GLib.unix_fd_add_full(GLib.PRIORITY_HIGH, fd, READABLE, lambda *_: tried(call) is not False)
