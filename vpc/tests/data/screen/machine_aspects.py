"""What the row `screen.open` proves on a test machine, one thing each (test-machines.md 4, ui-screen.md 5): the
pictures, a click and the wheel, two keyboard layouts, the dead man, the clipboard both ways, sound, lock and unlock.
The window of probe_window.py and the pictures themselves are the proof; every function writes its evidence."""
import asyncio
from pathlib import Path

from vpc.tests.data.desktop.seat import has, seat, texts
from vpc.tests.data.screen.machine_viewer import PAGE, Viewer
from vpc.tests.machines.case import keep, until
from vpc.tests.machines.cases.overview import act

AT = (0.5, 0.6)                                 # where the clicks go, as parts of the monitor
SOURCES = "gsettings set org.gnome.desktop.input-sources sources"
_PIXEL = ("python3 -c \"from PIL import Image; i=Image.open('/tmp/vpc-frame.jpg').convert('L'); "
          "print(i.getpixel((int(i.width*{0}), int(i.height*{1}))))\"")


async def pixel(world, frame: bytes, name: str) -> int:
    """The brightness at AT of a picture, read in the machine with PIL."""
    (world.out / name).write_bytes(frame)
    await world.m.put(world.out / name, "/tmp/vpc-frame.jpg")
    return int((await seat(world, _PIXEL.format(*AT))).strip())


async def pictures(world, monitors: list) -> None:
    """Each monitor alone, what a browser is sent, and all at once as the page shows them (640 wide, 10 a second)."""
    found = {}
    for one in monitors:
        viewer = await Viewer.open(world, one["id"])
        try:
            video = await viewer.wait("video")
            frame = await viewer.picture()
        finally:
            await viewer.close()
        (world.out / f"monitor-{one['id']}.jpg").write_bytes(frame)
        found[one["id"]] = {"w": video["w"], "h": video["h"], "bytes": len(frame)}
        wide = min(one["w"], 1280)              # without H.264 and VP8 it is JPEG, at most 1280 wide
        assert frame[:2] == b"\xff\xd8" and video["w"] == wide, f"{one}: {video}"
        assert abs(video["h"] - one["h"] * wide / one["w"]) <= 2, f"{one}: {video}"
    viewer = await Viewer.open(world, monitors[0]["id"], codecs=PAGE)
    try:
        video = await viewer.wait("video")
        flags, data = await viewer.wait("frame")
    finally:
        await viewer.close()
    found["browser"] = {"codec": video["codec"], "w": video["w"], "h": video["h"], "key": bool(flags & 1)}
    assert flags & 1 and data, f"the first picture is no key frame: {found['browser']}"
    every = [await Viewer.open(world, one["id"], maxw=640, fps=10, kbit=500) for one in monitors]
    try:
        found["all"] = [(await viewer.wait("video"))["w"] for viewer in every]
        for viewer in every:
            await viewer.picture()
    finally:
        for viewer in every:
            await viewer.close()
    assert found["all"] == [640] * len(monitors), found["all"]
    keep(world, "pictures.json", found)


def click(viewer: Viewer) -> None:
    viewer.send(t="btn", b=0, down=True)
    viewer.send(t="btn", b=0, down=False)


async def pointer(world, viewer: Viewer, monitor: dict) -> None:
    before = await viewer.quiet(2) or b""
    first = await pixel(world, before, "before-click.jpg") if before else None
    viewer.send(t="mv", x=AT[0], y=AT[1])
    click(viewer)
    x, y = monitor["x"] + AT[0] * monitor["w"], monitor["y"] + AT[1] * monitor["h"]
    await has(world, f"a click at {x:.0f},{y:.0f}",
              lambda e: e["ev"] == "press" and e["b"] == 1 and abs(e["x"] - x) <= 2 and abs(e["y"] - y) <= 2)
    after = await viewer.quiet(2)
    assert after, "no new picture came after the click"
    second = await pixel(world, after, "after-click.jpg")
    keep(world, "click.json", {"brightness before": first, "after": second})
    assert second > 150 and (first is None or first < 80), f"the picture did not change: {first} -> {second}"
    viewer.send(t="wheel", dx=0, dy=200, unit="px")          # two notches down
    events = await has(world, "the wheel", lambda e: e["ev"] == "scroll" and e["way"] == "down")
    keep(world, "wheel.json", [e for e in events if e["ev"] == "scroll"])


async def keys(world, viewer: Viewer) -> None:
    """A German and an Indian layout: a key by its place, and a text that the layout lacks."""
    found = {}
    for layout, code, letter, text in (("de", "KeyY", "z", "Grüße ಕನ್ನಡ"), ("in", "KeyK", "क", "plain ß € abc")):
        await seat(world, f"{SOURCES} \"[('xkb', '{layout}')]\"")
        await asyncio.sleep(3)                  # GNOME loads it, and the screen program hears of it
        for down in (True, False):
            viewer.send(t="key", code=code, down=down)
        await has(world, f"{letter!r} from {code} in {layout}", lambda e: e.get("text", "").endswith(letter))
        viewer.send(t="text", s=text)
        events = await has(world, f"{text!r} in {layout}", lambda e: e.get("text", "").endswith(text), 30)
        found[layout] = texts(events)
    await seat(world, f"{SOURCES} \"[('xkb', 'us')]\"")
    keep(world, "keys.json", found)


async def dead_man(world, viewer: Viewer) -> None:
    """A held Shift and then silence: the PC lets go by itself after 2 s."""
    viewer.send(t="key", code="ShiftLeft", down=True)
    await has(world, "Shift down", lambda e: e["ev"] == "down" and e["key"] == "Shift_L")
    await asyncio.sleep(4)                      # no word from here
    events = await has(world, "Shift let go", lambda e: e["ev"] == "up" and e["key"] == "Shift_L", 5)
    keep(world, "dead-man.json", events[-6:])


_CLIP = Path(__file__).resolve().parents[2] / "machines/fakes/clipwindow.py"


async def hold(world, text: str) -> None:
    """A program of the PC that has the text on the clipboard, until `pkill -f '[v]pc-hold'`."""
    await world.m.put(_CLIP, "/tmp/vpc-clip.py")
    await seat(world, f"setsid -f /usr/bin/python3 /tmp/vpc-clip.py hold '{text}' vpc-hold "
                      ">/tmp/vpc-hold.log 2>&1 </dev/null")

    async def held():
        return "held" in await seat(world, "cat /tmp/vpc-hold.log")
    await until("the program of the PC has the clipboard", held, 20, 0.5)


async def pasted(world) -> str:
    """What a program of the PC reads off the clipboard."""
    await world.m.put(_CLIP, "/tmp/vpc-clip.py")
    return await seat(world, "rm -f /tmp/vpc-clip.txt; timeout 20 /usr/bin/python3 /tmp/vpc-clip.py read "
                             "/tmp/vpc-clip.txt vpc-hold >/tmp/vpc-read.log 2>&1; cat /tmp/vpc-clip.txt")


async def clipboard(world, viewer: Viewer) -> None:
    viewer.send(t="paste", s="paste ß ಡ")
    events = await has(world, "the paste", lambda e: e.get("text", "").endswith("paste ß ಡ"), 30)
    await hold(world, "from the pc ₹")
    viewer.send(t="copy")
    said = await viewer.wait("clip")
    await seat(world, "pkill -f '[v]pc-hold'; true")
    keep(world, "clipboard.json", {"typed": texts(events), "copied": said["text"]})
    assert said["text"] == "from the pc ₹", said


async def sound(world, viewer: Viewer) -> None:
    viewer.send(t="audio", on=True)
    await asyncio.sleep(1)
    await seat(world, "setsid -f sh -c 'timeout 10 pacat --raw </dev/urandom' >/dev/null 2>&1 </dev/null")
    packet = await viewer.wait("sound", seconds=20)
    viewer.send(t="audio", on=False)
    keep(world, "sound.json", {"first packet, bytes": len(packet)})


async def lock(world, monitor: dict) -> None:
    """A locked desktop is never shown: the stream ends with `locked`, a new one too, and it comes back after unlock."""
    viewer = await Viewer.open(world, monitor["id"])
    try:
        await viewer.picture()
        await act(world, "power.lock")
        said = await viewer.wait("closed", seconds=30)
    finally:
        await viewer.close()
    assert said["reason"] == "locked", said
    viewer = await Viewer.open(world, monitor["id"])
    try:
        again = await viewer.wait("closed")
    finally:
        await viewer.close()
    await act(world, "power.unlock")

    async def shown():
        viewer = await Viewer.open(world, monitor["id"])
        try:
            kind, found = await viewer.next(20)
            while kind != "frame" and not (kind == "said" and found["t"] == "closed"):
                kind, found = await viewer.next(20)
            return kind == "frame"
        finally:
            await viewer.close()
    await until("the picture after the unlock", shown, 40, 2)
    keep(world, "lock.json", {"at the lock": said, "asked again while locked": again})
