"""The notice at the PC (SPEC talk 4.3, 5.6): it stays for the whole conversation, and the microphone is closed while
the desktop cannot show it. It is the desktop's own notification service, no window of ours."""
import html
import time
from concurrent import futures

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from ..screen.desktop import BUS, NAME, NOTES  # noqa: E402
from ..screen.loop import later, soon, tried  # noqa: E402

NAMES = ("org.gnome.Shell", NOTES[0])   # a shell that starts anew loses its notices without a word
SCHEMA, SHOWN_LOCKED = "org.gnome.desktop.notifications", "show-in-lock-screen"
OFF = "The microphone is off. {name} cannot hear this room."
IN_TIME = 3                     # seconds for the desktop to draw it
AT_THE_END = 1                  # for one that is still on its way then; the agent ends the program after 2
JOINERS = "\u200c\u200d"        # Python calls them not printable, but names in Indian scripts need them


def words(name: str, phase: str, room: str) -> tuple[str, str, list[str]]:
    """(title, second line, buttons) of the notice. `default` is a click on it and draws no button."""
    name = "".join(one for one in name if one.isprintable() or one in JOINERS) or "Somebody"
    # GNOME's locked screen shows one cut line and reads the title as markup too, the banner shows an escaped title as
    # it stands: so the microphone comes first, and nothing of markup is in it
    plain = name.replace("&", "+").replace("<", "").replace(">", "") or "Somebody"
    hears = phase == "open" and room == "on"
    title = f"Microphone on: {plain} hears this room" if hears else f"Microphone off: {plain} is talking here"
    if room in ("muted", "unseen"):
        body = OFF
    elif phase in ("paused", "waiting"):
        body = "The line is interrupted. The microphone is off."
    elif room == "mic_off":
        body = "The microphone is muted in the settings of this PC. {name} cannot hear this room."
    elif phase == "ringing":
        body = "The microphone opens after the tone."
    else:
        body = "{name} can hear this room. The microphone is on."
    first = ["unmute", "Switch the microphone on"] if room == "muted" else ["mute", "Mute the microphone"]
    return title, body.format(name=html.escape(name, quote=False)), ["default", "", *first, "end", "End"]


def _settings():
    source = Gio.SettingsSchemaSource.get_default()
    found = source and source.lookup(SCHEMA, True)
    return Gio.Settings.new(SCHEMA) if found and found.has_key(SHOWN_LOCKED) else None


class Notice:
    def __init__(self, desktop, name: str, pressed, lost, changed, numbered):
        """pressed(action): "mute", "unmute" or "end". lost(back): the owner of one of the two names went, or both are
        back. changed(): the PC was locked or unlocked, the setting changed, or the notice could not be sent again.
        numbered(id): the desktop has one under this number now."""
        self._desktop, self._name, self._numbered = desktop, name, numbered
        self._pressed, self._lost, self._changed = pressed, lost, changed
        self.up = False                             # the service has it
        self._id, self._before, self._words, self._over = 0, 0, None, False      # before: the one that is just going
        self._gone: set = set()
        self._asks = futures.ThreadPoolExecutor(1)
        self._late: futures.Future | None = None    # the answer to a notice that was not drawn in time
        self._due, self._again_at = False, 0.0
        self._locked = desktop.locked()
        self._settings = _settings()
        desktop.on_lock(self._lock)
        desktop.listen(NOTES, "ActionInvoked", self._action)
        desktop.listen(NOTES, "NotificationClosed", self._shut)
        for one in NAMES if desktop.bus else ():
            desktop.bus.signal_subscribe(BUS[0], BUS[2], "NameOwnerChanged", BUS[1], one, Gio.DBusSignalFlags.NONE,
                                         lambda *got: tried(self._owner, *got[5].unpack()))
        if self._settings:
            self._settings.connect(f"changed::{SHOWN_LOCKED}", lambda *_: soon(changed))
            self._settings.get_boolean(SHOWN_LOCKED)    # GLib tells of changes only of what was read

    def seen(self) -> bool:
        """Whether the settings of the PC let somebody see it now."""
        return not self._locked or bool(self._settings and self._settings.get_boolean(SHOWN_LOCKED))

    def show(self, phase: str, room: str) -> bool:
        """Sends it when its words are new or it is not there. False: nobody can see it."""
        wanted = words(self._name, phase, room)
        if wanted != self._words or not self.up:
            self._words = wanted
            self._send()
        return self.up and self.seen()

    def close(self) -> None:
        self._over = True
        if self.up:
            self.up = False
            self._take_away(self._id)
        if self._late:
            # shortcut: one that takes longer still stays until somebody closes it; the program has to end now
            futures.wait([self._late], AT_THE_END)
            self._drop_late()

    def _send(self) -> None:
        """The one before goes, then a new one comes, for two faults of GNOME 42: it drops the buttons of a notice that
        is changed in place, and after a banner is closed it draws the next only when another notice arrives."""
        if self._over or self._gone or self._late:          # late: a desktop that hangs gets no second one meanwhile
            self.up = False
            return
        if self._id:
            self._before, self._id = self._id, 0
            self._take_away(self._before)
        summary, body, actions = self._words
        # `transient`: GNOME takes such a notice away when its banner is hidden (Super+N, Escape) and reports it
        # closed, so it comes back; of any other it says nothing. A banner that is in view stays as it is.
        hints = {"urgency": GLib.Variant("y", 2), "resident": GLib.Variant("b", True),
                 "transient": GLib.Variant("b", True), "x-gnome-privacy-scope": GLib.Variant("s", "system")}
        asked = self._asks.submit(self._desktop.ask, NOTES, "Notify", GLib.Variant("(susssasa{sv}i)", (
            NAME, 0, "audio-input-microphone", summary, body, actions, hints, 0)), 60_000)
        in_time = futures.wait([asked], IN_TIME).done
        answer = asked.result() if in_time else None
        self.up = bool(answer)
        if answer:
            self._id = answer[0]
            self._numbered(self._id)
        elif not in_time:
            self._late = asked
            asked.add_done_callback(lambda _: soon(self._drop_late))

    def _drop_late(self) -> None:
        """Drawn after all: nobody here knew its number, so its buttons did nothing. The next try sends a new one."""
        late = self._late
        if late and late.done():
            self._late = None
            if answer := late.result():
                self._take_away(answer[0])

    def _take_away(self, number: int) -> None:
        self._desktop.ask(NOTES, "CloseNotification", GLib.Variant("(u)", (number,)))

    # ---- what the desktop says

    def _lock(self, on: bool) -> None:
        self._locked = on
        if self._words:
            self._send()                            # at each lock and unlock
            self._changed()

    def _action(self, number: int, action: str) -> None:
        if not number or number not in (self._id, self._before) or self._over:
            return                                  # `before`: pressed while the words changed
        if action == "default":
            self._again()                           # the click took the banner away
        else:
            self._pressed(action)

    def _shut(self, number: int, _reason: int) -> None:
        if number == self._id and not self._over:
            self._again()

    def _again(self) -> None:
        """Whoever closes it gets it again at once, but not more often than once a second."""
        if not self._due:
            self._due = True
            later(max(0, self._again_at + 1 - time.monotonic()), self._resend)

    def _resend(self) -> None:
        self._due, self._again_at = False, time.monotonic()
        if not self._over and not self._gone:
            self._send()
            if not self.up:
                self._changed()

    def _owner(self, name: str, old: str, new: str) -> None:
        if old:
            self._gone.add(name)
            self.up, self._id, self._before = False, 0, 0       # what was shown is lost with it
            self._lost(False)
        if new and name in self._gone:
            self._gone.discard(name)
            if not self._gone:
                self._lost(True)
