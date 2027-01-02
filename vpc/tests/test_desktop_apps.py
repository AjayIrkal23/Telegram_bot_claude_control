"""The list of apps follows the PC by itself: one that is started or closed at the desktop, installed or removed, or
switched at login is in the next message, with no press in Assist. The area as the app meets it, then the real helper
that watches, against a private GNOME Shell of this PC on X11 (Wnck) and on Wayland (the signal of our extension).
Nothing reaches the real desktop."""
import asyncio
import contextlib
import shutil
import subprocess
from pathlib import Path

import pytest
from data.desktop.session import PYTHON, XVFB, Shell, agent, shell_version
from test_desktop_area import desk, within  # noqa: F401 - `desk` is a fixture

from vpc.agent.desktop import apps, follow

VPC = Path(__file__).resolve().parents[1]
TITLES = Path(__file__).parent / "data" / "desktop" / "windows.py"
UUID = "virtual-pc@docketrun"
BUILD = "gnome-42" if shell_version() < 45 else "gnome-46"
APP, NEW = "org.vpc.Windows.desktop", "org.vpc.New.desktop"
ENTRY = "[Desktop Entry]\nType=Application\nName={0}\nExec=true\nStartupWMClass={1}\n"

needs_shell = pytest.mark.skipif(not shell_version(), reason="not here: gnome-shell")


def test_the_list_that_is_open_is_sent_again_when_a_window_has_closed(desk):  # noqa: F811
    async def body(world, b):
        answer = await b.ask("sub", topic="apps", args={})
        assert answer["ok"], answer
        first = (await b.kind("ev"))["data"]
        assert [row["running"] for row in first["rows"]] == [True, False]
        desk.windows = []                                   # closed at the PC: no action of the app
        follow.of(world.app).heard({"from": "windows"})     # what the watcher says then
        second = (await b.kind("ev"))["data"]
        assert [row["running"] for row in second["rows"]] == [False, False]
    within(desk, body)


def _home(tmp_path_factory, wm_class: str) -> dict:
    top = tmp_path_factory.mktemp("apps")
    (top / "data" / "applications").mkdir(parents=True)
    (top / "data" / "applications" / APP).write_text(ENTRY.format("Two windows", wm_class))
    return {"XDG_DATA_HOME": str(top / "data"), "XDG_CONFIG_HOME": str(top / "config")}


@pytest.fixture(scope="module")
def x11(tmp_path_factory):
    if not XVFB or shell_version() >= 49:
        pytest.skip("not here: a GNOME Shell with X11 and Xvfb")
    home = _home(tmp_path_factory, "Windows.py")            # what WM_CLASS of the windows says
    with Shell(x11=XVFB, env=home) as made:
        yield made


@pytest.fixture(scope="module")
def wayland(tmp_path_factory):
    home = _home(tmp_path_factory, "windows.py")            # what their app_id says
    shutil.copytree(VPC / "extension" / BUILD, Path(home["XDG_DATA_HOME"]) / "gnome-shell" / "extensions" / UUID)
    with Shell(monitors=["1280x720"], env=home, extensions=[UUID]) as made:
        for _ in range(300):
            if made.on_bus("in.docketrun.Pc1"):
                break
            subprocess.run(["sleep", "0.1"])
        assert made.on_bus("in.docketrun.Pc1"), "the extension never came"
        yield made


async def follows(ctx, env: dict, installs: bool) -> None:
    seen: asyncio.Queue = asyncio.Queue()
    task = asyncio.ensure_future(apps.watch(ctx, {}, seen.put))

    async def until(app_id: str, test, what: str):
        try:
            while True:
                data = await asyncio.wait_for(seen.get(), 20)
                if test(next((row for row in data["rows"] if row["id"] == app_id), None)):
                    return
        except asyncio.TimeoutError:
            raise AssertionError(f"the list never said by itself that {what}") from None
    opened = None
    try:
        await until(APP, lambda row: row and not row["running"], "the app is there and not running")
        opened = subprocess.Popen([PYTHON, str(TITLES), "one"], env=env, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
        await until(APP, lambda row: row["running"], "it was started")
        opened.kill()
        opened.wait()
        await until(APP, lambda row: not row["running"], "it was closed at the PC")
        if installs:
            new = Path(env["XDG_DATA_HOME"]) / "applications" / NEW
            new.write_text(ENTRY.format("Installed now", "nothing"))
            await until(NEW, bool, "an app was installed")
            new.unlink()
            await until(NEW, lambda row: row is None, "it was removed")
            await apps.autostart(ctx, {"id": APP, "on": True})
            await until(APP, lambda row: row["autostart"], "it starts at login")
    finally:
        if opened:
            opened.kill()
            opened.wait()
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        follow.end(ctx.app)
        await asyncio.sleep(0.5)                            # the helper ends before the loop does


@needs_shell
def test_on_x11_the_list_follows_by_itself(x11, monkeypatch):
    ctx = agent(x11.env, monkeypatch)
    asyncio.run(follows(ctx, x11.env, installs=True))


@needs_shell
def test_on_wayland_our_extension_says_when_an_app_starts_and_ends(wayland, monkeypatch):
    ctx = agent(wayland.env, monkeypatch)
    asyncio.run(follows(ctx, wayland.env, installs=False))
