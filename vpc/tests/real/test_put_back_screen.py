"""The live screen of a real PC, when nobody has touched the desk for ten minutes: the first picture of each monitor and
of all at once (only size and codec are looked at, nothing is kept), and through the real input path the pointer one
pixel away and back. While Face Guard is locked, instead: that a movement is held."""
import asyncio
import json

import pytest

from vpc.agent.areas import screen
from vpc.screen.capture import Capture
from vpc.screen import xlib
from vpc.tests.real import book
from vpc.tests.real.hands import Browser, idle, left_alone

CODECS = ["avc1.42C028", "avc1.640028", "vp8", "jpeg"]


def rows_of_monitors(pc) -> list[dict]:
    rows = pc.run(screen.monitors(pc.ctx))
    if not rows:
        pytest.skip("nobody is logged in to a desktop at this PC")
    screen._capture.setdefault(pc.ctx.app, Capture())
    return rows


@pytest.fixture
def monitors(pc) -> list[dict]:
    left_alone(pc)
    if pc.run(screen._guard_locked(False)):
        pytest.skip("Face Guard holds this PC")
    return rows_of_monitors(pc)


def open_screen(pc, monitor: str) -> tuple[Browser, asyncio.Future]:
    browser = Browser()
    wanted = {"monitor": monitor, "codecs": CODECS, "maxw": 1280, "fps": 5, "kbit": 2000, "audio": False, "rtc": False}
    return browser, asyncio.ensure_future(pc.areas.sockets["screen"](pc.ctx, browser, wanted))


async def message(browser: Browser, kind: str) -> dict:
    while True:
        got = await asyncio.wait_for(browser.got.get(), 30)
        if isinstance(got, dict) and got["t"] == kind:
            return got
        if isinstance(got, dict) and got["t"] in ("error", "closed"):
            raise AssertionError(got.get("msg") or got.get("reason"))


async def first_picture(browser: Browser) -> tuple[str, int, int]:
    about = await message(browser, "video")
    while not isinstance(await asyncio.wait_for(browser.got.get(), 30), bytes):
        pass
    return about["codec"], about["w"], about["h"]


async def pictures(pc, ids: list[str]) -> list[tuple]:
    opened = [open_screen(pc, one) for one in ids]
    try:
        return await asyncio.gather(*(first_picture(browser) for browser, _ in opened))
    finally:
        for browser, _ in opened:
            browser.leaves()
        await asyncio.gather(*(served for _, served in opened))


def test_each_monitor_and_all_at_once_show_a_first_picture(pc, monitors):
    ids = [row["id"] for row in monitors][:screen.MOST]
    for one in ids:
        codec, w, h = pc.run(pictures(pc, [one]), 60)[0]
        assert w > 0 and h > 0
        book.said.append(f"{one}: the first picture is {w} x {h}, {codec}")
    if len(ids) > 1:
        assert len(pc.run(pictures(pc, ids), 90)) == len(ids)
    book.note("screen.open")


def move(browser: Browser, on: dict, x: int, y: int) -> None:
    browser.says(json.dumps({"t": "mv", "x": (x - on["x"]) / (on["w"] - 1), "y": (y - on["y"]) / (on["h"] - 1)}))


def test_the_pointer_moves_one_pixel_and_back(pc, monitors, monkeypatch):
    """X11 says where the pointer is. On Wayland nobody can ask, so it goes from the middle of a monitor and the sign
    that the input arrived is that the desktop counts somebody as there."""
    env = pc.run(pc.ctx.env())
    display = None
    if pc.run(screen._backend(pc.ctx, env)) == "x11":
        for name in ("DISPLAY", "XAUTHORITY"):
            monkeypatch.setenv(name, env.get(name, ""))
        display = xlib.connect()
    x, y = xlib.pointer(display) if display else (monitors[0]["x"] + monitors[0]["w"] // 2,
                                                  monitors[0]["y"] + monitors[0]["h"] // 2)
    on = next((m for m in monitors if m["x"] <= x < m["x"] + m["w"] and m["y"] <= y < m["y"] + m["h"]), monitors[0])

    async def to(browser: Browser, px: int, wrong: str):
        move(browser, on, px, y)
        await asyncio.sleep(1)
        assert not display or xlib.pointer(display) == (px, y), wrong

    async def there_and_back():
        browser, served = open_screen(pc, on["id"])
        try:
            await first_picture(browser)
            try:
                await to(browser, x + 1 if x + 1 < on["x"] + on["w"] else x - 1, "the pointer did not move")
            finally:
                await to(browser, x, f"the pointer was NOT put back to {x}, {y}")
        finally:
            browser.leaves()
            await served
    try:
        pc.run(there_and_back(), 60)
        assert idle(pc) < 5, "the desktop did not see the movement"
    finally:
        if display:
            xlib.X.XCloseDisplay(display)


def test_while_face_guard_is_locked_a_movement_is_held(pc):
    if not pc.run(screen._guard_locked(False)):
        pytest.skip("Face Guard does not hold this PC now")
    on = rows_of_monitors(pc)[0]

    async def held() -> str:
        browser, served = open_screen(pc, on["id"])
        try:
            said = await message(browser, "control")
            move(browser, on, on["x"], on["y"])
            return said["reason"]
        finally:
            browser.leaves()
            await served
    assert pc.run(held(), 60) == "face_guard"
