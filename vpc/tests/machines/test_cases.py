"""What a case sends and does, where that is worked out here and not on the machine."""
import asyncio
import json
from types import SimpleNamespace

from vpc.tests.machines.cases import desktop, overview, screen
from vpc.tests.machines.cases.displays import SECOND, _layout

MODES = [{"id": "big", "w": 1920, "h": 1080}, {"id": "small", "w": 800, "h": 600}]


def monitor(connector: str, x: int) -> dict:
    return {"connector": connector, "mode": "big", "x": x, "y": 0, "scale": 1.0, "transform": 0, "primary": not x,
            "enabled": True, "modes": MODES}


def places(monitors: list, **second) -> dict:
    return {one["connector"]: one["x"] for one in json.loads(_layout(monitors, **second))}


def test_the_monitors_stay_side_by_side_when_the_second_one_shrinks():
    three = [monitor("Virtual-1", 0), monitor(SECOND, 1920), monitor("Virtual-3", 3840)]
    assert places(three, mode="small") == {"Virtual-1": 0, SECOND: 1920, "Virtual-3": 2720}
    assert places(three) == {"Virtual-1": 0, SECOND: 1920, "Virtual-3": 3840}


def test_the_probe_window_is_taken_once_the_desktop_knows_its_program(monkeypatch):
    """GNOME reads a new desktop entry some seconds late: until then the window of the probe is "window:N"."""
    shows, looked = ["window:10", "vpc-probe.desktop"], []

    async def rows(*_):
        looked.append(shows[min(len(looked), len(shows) - 1)])
        return [{"id": 7, "title": "vpc probe", "app": looked[-1]}]

    async def nothing(*_, **__):
        pass

    for name in ("close_probe", "seat", "has"):
        monkeypatch.setattr(desktop, name, nothing)
    monkeypatch.setattr(overview, "rows", rows)
    world = SimpleNamespace(m=SimpleNamespace(column="26.04-wayland", put=nothing))
    assert asyncio.run(desktop._window(world)) == 7
    assert looked == shows, "taken while the desktop did not know its program yet"


def test_the_phone_is_read_while_the_steps_of_the_screen_run(monkeypatch):
    """Unread for half a minute, the agent cuts the phone, and the screen with it."""
    read = []

    class Socket:
        async def receive(self):
            await asyncio.sleep(0.001)
            read.append("a message")
            return SimpleNamespace(type=SimpleNamespace(name="TEXT"))

    class Watcher:
        async def picture(self):
            pass

        async def close(self):
            pass

    async def nothing(*_):
        pass

    async def a_long_step(*_):
        before = len(read)
        await asyncio.sleep(0.05)
        assert len(read) > before, "nothing read the phone during a step of the screen"

    async def monitors(*_):
        return [{"id": "Virtual-1", "primary": True}]

    async def opened(*_):
        return Watcher()

    for name in ("close_probe", "open_probe", "again", "measure"):
        monkeypatch.setattr(screen, name, nothing)
    for name in ("pictures", "keys", "dead_man", "clipboard", "sound", "lock"):
        monkeypatch.setattr(screen.aspects, name, nothing)
    monkeypatch.setattr(screen.aspects, "pointer", a_long_step)
    monkeypatch.setattr(screen, "rows", monitors)
    monkeypatch.setattr(screen.Viewer, "open", opened)

    async def run() -> None:
        await screen._screen(SimpleNamespace(d=SimpleNamespace(ws=Socket())))
        after = len(read)
        await asyncio.sleep(0.02)
        assert len(read) == after, "the reading goes on after the steps"
    asyncio.run(run())
