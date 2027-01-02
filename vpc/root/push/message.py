"""What a browser gets (contracts 19.4): JSON that an iPhone shows by itself and `sw.js` everywhere else. Whatever comes
from outside is text in it; the address that a tap opens is made here from the id of a page."""
import base64
import hashlib
import json
import time
from dataclasses import dataclass
from urllib.parse import urlencode

from vpc.common import registry

BODY = 500                              # characters: with the longest tag that comes, all of it is below 3,000 bytes
VIEWS = {*registry.PAGES, "approve"}
DAY = 86400
TTL = {"ask": 300, "forward": 3600, "away": 21600}     # how long the service keeps it for a phone that is off


@dataclass(frozen=True, eq=False)
class Note:
    """One thing to tell. `tag` without the name of the PC; `at`: the time of day when it happened."""
    kind: str
    text: str
    view: str
    tag: str
    silent: bool
    at: float

    @property
    def ttl(self) -> int:
        return TTL.get(self.tag, TTL.get(self.kind, DAY))


def in_quiet_hours(quiet: str, moment: float) -> bool:
    """quiet: "22:30-07:00" in the time of this PC, "" for none."""
    if not quiet:
        return False
    time.tzset()                        # he may have changed the time zone since we were started
    now = time.strftime("%H:%M", time.localtime(moment))
    begin, end = quiet.split("-")
    return begin <= now < end if begin < end else now >= begin or now < end


def _clean(text: str) -> str:
    """Without control characters and direction marks. A tab or a hard space still keeps two words apart, and the
    joiners stay, without which Hindi and some emoji are written wrongly."""
    return "".join(c if c in "\n\u200c\u200d" or c.isprintable() else " " if c.isspace() else "" for c in text)


def full_tag(pc: str, note: Note) -> str:
    return f"{pc}:{note.tag}"


def topic(pc: str, note: Note) -> str:
    """A newer message with the same one takes the place of one that still waits at the service."""
    return base64.urlsafe_b64encode(hashlib.sha256(full_tag(pc, note).encode()).digest()).decode()[:32]


def build(pc: str, origin: str, note: Note, silent: bool) -> bytes:
    """origin: the page on which the device is connected."""
    view = note.view if note.view in VIEWS else ""
    shown = {
        "title": pc, "body": _clean(note.text)[:BODY], "lang": "en",
        "navigate": f"{origin}/" + (f"?{urlencode({'pc': pc, 'view': view})}" if view else ""),
        "tag": full_tag(pc, note), "silent": silent, "timestamp": round(note.at * 1000),
        "icon": f"/icons/{pc}-192.png", "badge": "/icons/badge-96.png",
    }
    if note.kind == "access":           # the only button: it opens a question, takes access away and gives none
        shown["actions"] = [{"action": "lock", "title": "Lock everything", "navigate": f"{origin}/?view=lock"}]
    return json.dumps({"web_push": 8030, "notification": shown}, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8", "replace")
