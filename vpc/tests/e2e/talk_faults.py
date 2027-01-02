"""What the tests of the faults (`test_talk_ends.py`) share: the words of the app, what a page or a paired device of
their own can be made to do, and what counts as sound in a file. No tests in here."""
import asyncio
import signal
import time
from contextlib import contextmanager

from client import Device
from talk_measure import loudest
from talk_sound import Tap
from talk_world import OPEN, PIN, World
from test_screen_world import until

VOLUME = ("30%", "yes")             # of the PC's loudspeaker before any conversation: below the tone's, and muted
MUTED = "The room has switched its microphone off."
GONE = "The microphone or speaker of {pc} was unplugged."
ENDED_HERE = ("It was ended at {pc}. For 2 minutes its microphone stays off until somebody there switches it on.")
CUT = "The line is interrupted. The microphone of {pc} is closed."
HIDDEN = """Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
            document.dispatchEvent(new Event('visibilitychange'))"""
SHOWN = "delete document.visibilityState; document.dispatchEvent(new Event('visibilitychange'))"
SOUND = (".wav", ".ogg", ".opus", ".pcm", ".raw", ".flac", ".mp3", ".webm", ".m4a")
SECOND = 32_000                     # bytes of one second of sound without a head: 16,000 samples of 16 bit
SQLITE = (b"SQLite format 3\0", b"\x37\x7f\x06\x82", b"\x37\x7f\x06\x83")      # a database, its write-ahead log


def as_before(world: World) -> None:
    world.sound.pactl("set-sink-volume", "speaker", VOLUME[0])
    world.sound.pactl("set-sink-mute", "speaker", "1")


def rang(tap: Tap, since: float) -> bool:
    """The tone begins with 660 Hz, which nothing else in this test makes."""
    return loudest(tap.heard(since, time.monotonic()), 660)[0] > 150


def open_again(world: World, browser, tap: Tap, since: float) -> None:
    """The app has come back by itself, and the tone rang before the microphone opened."""
    browser.wait(OPEN, 30)
    until(lambda: world.recordings.now() == 1, 3, "the recording")
    assert rang(tap, since), "the line opened again without a tone"


async def by_hand(world: World, then):
    """A paired and unlocked device of its own, which asks what no page lets him ask."""
    async with Device(world.stack, world.pc.name) as phone:
        await phone.connect()
        await phone.pair((await asyncio.to_thread(world.pc.admin, "pair"))["code"])
        await phone.auth()
        unlocked = await phone.ask("unlock", seal=phone.seal(pin=PIN))
        assert unlocked["ok"], unlocked
        return await then(phone)


@contextmanager
def notices_hidden_when_locked(world: World):
    """A PC whose settings show no notices while it is locked. Gives a `lock(on)` for its screen saver."""
    keyfile = world.pc.dir / "config/glib-2.0/settings/keyfile"
    keyfile.parent.mkdir(parents=True, exist_ok=True)
    keyfile.write_text("[org/gnome/desktop/notifications]\nshow-in-lock-screen=false\n")

    def lock(on: bool) -> None:
        world.services.log.signal(signal.SIGUSR1 if on else signal.SIGUSR2)
    try:
        yield lock
    finally:
        lock(False)
        keyfile.unlink()


def check_log(answer: dict) -> None:
    """Each conversation stands in the activity log with its end and its seconds."""
    assert answer.get("ok"), answer
    rows = answer["data"]["rows"]
    opened = [row for row in rows if row["ev"] == "talk_open"]
    ends = [row["detail"] for row in rows if row["ev"] == "talk_close"]
    print(f"MEASURED activity: {len(opened)} talk_open, {len(ends)} talk_close "
          f"({', '.join(sorted(end['why'] for end in ends))})")
    assert ends and all(isinstance(end["seconds"], int) and end["why"] for end in ends), ends
    assert opened and len(opened) - len(ends) in (0, 1), (     # one more: the agent that was killed wrote no end
        f"{len(opened)} talk_open for {len(ends)} talk_close")
    assert max(end["seconds"] for end in ends) >= 2


def holds_sound(path) -> bool:
    with path.open("rb") as file:
        head = file.read(12)
    return (path.suffix in SOUND or head.startswith((b"OggS", b"fLaC", b"ID3"))
            or head.startswith(b"RIFF") and head[8:] == b"WAVE")


def large_for_other_reasons(folder, path) -> bool:
    """The programs, the web app, and the browser's memory of its own figures (`.pma`) and its databases."""
    parts = path.relative_to(folder).parts
    if {"bin", "web"} & set(parts) or path.suffix == ".pma":
        return True
    with path.open("rb") as file:
        return parts[0] == "tmp" and file.read(16).startswith(SQLITE)      # `tmp` holds the browser's profile


def check_files(folders: list) -> None:
    """No file in the folders of the world holds sound."""
    files = [(folder, path) for folder in folders for path in folder.rglob("*") if path.is_file()]
    assert len(files) > 20 and not [path for _, path in files if holds_sound(path)]
    # Raw sound and bare Opus packets have no head, so a file is judged by its size.
    big = [path for folder, path in files
           if path.stat().st_size >= SECOND and not large_for_other_reasons(folder, path)]
    assert not big, f"files that could hold sound: {big}"
