"""The two measured figures of V20 (SPEC.md 3): how long a click takes until the picture changes, and a key until the
terminal shows it, each at once and with the delay of the real server (0.18 s each way, contracts 14.2). The goals
are estimates, so the figures are written down and only a stream that stands fails."""
import asyncio
import statistics
import time

from vpc.tests.data.screen.machine_viewer import Viewer
from vpc.tests.machines.case import keep
from vpc.tests.machines.cases.overview import act

ONE_WAY = 0.18
GOALS = {"click on the direct path": 150, "key in a terminal": 500}            # ms
_SIZE = {"cols": 80, "rows": 24}


async def _click_ms(world, monitor: str, delay: float) -> int:
    viewer = await Viewer.open(world, monitor, delay=delay)
    try:
        await viewer.picture()
        viewer.send(t="mv", x=0.5, y=0.6)
        found = []
        for _ in range(5):                      # each click turns the window dark or light
            await viewer.quiet(1.5)
            began = time.monotonic()
            viewer.send(t="btn", b=0, down=True)
            viewer.send(t="btn", b=0, down=False)
            await viewer.picture(10)
            found.append(time.monotonic() - began)
        return round(statistics.median(found) * 1000)
    finally:
        await viewer.close()


async def _key_ms(world, delay: float) -> int:
    ident = (await act(world, "term.new", _SIZE))["id"]
    ticket = (await act(world, "term.attach", {"id": ident, **_SIZE}))["ticket"]
    ws = await world.d.http.ws_connect(world.d.url("/ws/term"), headers={"Origin": world.d.origin})
    try:
        await ws.send_json({"ticket": ticket})
        assert (await ws.receive_json())["t"] == "ok"
        await _until(ws, None, 2)               # the prompt
        found = []
        for letter in b"qwxzk":
            began = time.monotonic()
            await asyncio.sleep(delay)
            await ws.send_bytes(bytes([letter]))
            await _until(ws, bytes([letter]), 10)
            await asyncio.sleep(delay)
            found.append(time.monotonic() - began)
        return round(statistics.median(found) * 1000)
    finally:
        await ws.close()
        await act(world, "term.close", {"id": ident, "everything": True})


async def _until(ws, needle: bytes | None, seconds: float) -> None:
    """Reads the terminal until `needle` comes; without one, until it has been quiet or `seconds` are over."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            message = await ws.receive(max(0.05, end - time.monotonic()) if needle else 0.5)
        except asyncio.TimeoutError:
            if needle is None:
                return
            continue
        data = message.data if isinstance(message.data, bytes) else b""
        if needle and needle in data:
            return
    assert needle is None, f"the terminal did not show {needle!r} within {seconds:.0f} s"


async def measure(world, monitor: str) -> None:
    figures = {"click, at once": await _click_ms(world, monitor, 0.0),
               "click, through the server": await _click_ms(world, monitor, ONE_WAY),
               "key, at once": await _key_ms(world, 0.0),
               "key, through the server": await _key_ms(world, ONE_WAY)}
    keep(world, "delay.json", {"ms": figures, "goals of SPEC.md 3, ms": GOALS,
                               "note": "a virtual machine without a graphics card, the software encoder"})
