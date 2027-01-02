"""girni's stack, private: GNOME Shell on X11 on a server of its own (Xvfb), with its own D-Bus and home. The agent's own
code lists, shows and closes windows, moves the clipboard and lays out the display through the helpers as they run on a
real PC. Nothing of it reaches the real desktop."""
import asyncio
import json
import subprocess
import time
from pathlib import Path

import pytest
from data.desktop.session import PYTHON, XVFB, Shell, agent, shell_version

from vpc.agent.context import VpcError, local_ctx
from vpc.agent.desktop import apply, apps, clipboard, displays, windows

pytestmark = pytest.mark.skipif(not XVFB or not 0 < shell_version() < 49,
                                reason="not here: a GNOME Shell with X11 and Xvfb (GNOME 49 took X11 away)")
TITLES = Path(__file__).parent / "data" / "desktop" / "windows.py"
ENTRY = "[Desktop Entry]\nType=Application\nName=Two windows\nExec=true\nStartupWMClass=Windows.py\n"


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    """Data and configuration of the private desktop, kept over a restart of the shell."""
    top = tmp_path_factory.mktemp("x11")
    (top / "data" / "applications").mkdir(parents=True)
    (top / "data" / "applications" / "org.vpc.Windows.desktop").write_text(ENTRY)
    return {"XDG_DATA_HOME": str(top / "data"), "XDG_CONFIG_HOME": str(top / "config")}


@pytest.fixture(scope="module")
def shell(home):
    with Shell(x11=XVFB, env=home) as made:
        yield made


@pytest.fixture
def ctx(shell, monkeypatch):
    return agent(shell.env, monkeypatch, pc="girni", shared=True)


def two_windows(env):
    made = subprocess.Popen([PYTHON, str(TITLES), "one", "two"], env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True)
    assert made.stdout.readline().strip() == "ready"
    return made


async def rows(ctx, *titles) -> dict:
    for _ in range(100):
        found = {one["title"]: one for one in (await windows.topic(ctx, {}))["rows"]}
        if set(titles) <= set(found):
            return found
        await asyncio.sleep(0.1)
    raise AssertionError(f"the windows never came: {found}")


async def later(ctx) -> dict:
    await asyncio.sleep(0.5)
    return {one["id"]: one for one in (await windows.topic(ctx, {}))["rows"]}


def test_the_windows_of_x11_are_listed_shown_minimised_and_closed(ctx):
    env = asyncio.run(ctx.env())
    opened = two_windows(env)

    async def go():
        assert await windows.backend(ctx, env) == "x11"
        found = await rows(ctx, "one", "two")
        assert {"id", "title", "app", "pid", "monitor", "focused", "minimized"} <= set(found["one"])
        assert found["one"]["app"] == "org.vpc.Windows.desktop"         # for the icon and the mark in the list of apps
        assert found["one"]["pid"] == opened.pid and found["one"]["monitor"] == 0
        assert {r["id"]: r["running"] for r in (await apps.topic(ctx, {}))["rows"]}["org.vpc.Windows.desktop"] is True
        one, two = found["one"]["id"], found["two"]["id"]
        await windows.activate(ctx, {"id": one})
        assert (await later(ctx))[one]["focused"] is True
        await windows.minimize(ctx, {"id": one})
        assert (await later(ctx))[one]["minimized"] is True
        await windows.activate(ctx, {"id": one})
        assert (await later(ctx))[one]["minimized"] is False
        await windows.close(ctx, {"id": two})
        assert two not in await later(ctx)
        with pytest.raises(VpcError) as error:
            await windows.close(ctx, {"id": two})
        assert error.value.code == "not_found"
    try:
        asyncio.run(go())
        assert opened.stdout.readline().strip() == "closed two"
    finally:
        opened.kill()
        opened.wait()


def test_force_quit_ends_the_window_s_own_program_whatever_the_window_claims(ctx):
    """`_NET_WM_PID` is whatever a program says about itself: one in a container or on another PC says a number that
    belongs to somebody else here."""
    env = asyncio.run(ctx.env())
    victim = subprocess.Popen(["sleep", "60"])
    opened = two_windows(env)

    async def go():
        one = (await rows(ctx, "one", "two"))["one"]["id"]
        subprocess.run(["xprop", "-id", str(one), "-f", "_NET_WM_PID", "32c", "-set", "_NET_WM_PID", str(victim.pid)],
                       env=env, check=True, timeout=10)
        assert (await rows(ctx, "one"))["one"]["pid"] == opened.pid
        await windows.force_quit(ctx, {"id": one})
    try:
        asyncio.run(go())
        assert opened.wait(5) == -9
        assert victim.poll() is None, "the program that the window named was killed"
    finally:
        for one in (victim, opened):
            one.kill()
            one.wait()


def test_a_window_that_the_desktop_does_not_show_is_not_reported_as_shown(ctx, shell):
    """With the overview open (and with a locked screen) GNOME ignores the request; the page must not say it was done."""
    env = asyncio.run(ctx.env())
    opened = two_windows(env)

    async def go():
        one = (await rows(ctx, "one", "two"))["one"]["id"]
        shell.overview(True)
        time.sleep(0.5)
        with pytest.raises(VpcError) as error:
            await windows.activate(ctx, {"id": one})
        assert error.value.code == "failed" and "girni" in error.value.msg
        shell.overview(False)
        time.sleep(0.5)
        await windows.activate(ctx, {"id": one})
        assert (await later(ctx))[one]["focused"] is True
    try:
        asyncio.run(go())
    finally:
        shell.overview(False)
        opened.kill()
        opened.wait()


@pytest.mark.parametrize("text", ["plain", "-x --looks like an option", "ಕನ್ನಡ 😀\nsecond line", "long " * 20_000])
def test_the_clipboard_goes_both_ways(ctx, text):
    async def go():
        try:
            await clipboard.set_(ctx, {"text": text})
            assert await clipboard.get(ctx, {}) == {"text": text}
        finally:
            await clipboard.teardown(ctx.app)
    asyncio.run(go())


@pytest.mark.parametrize("text", ["from Windows\r\nsecond line\r\n", "an old Mac\rsecond line", ""])
def test_a_text_with_the_line_ends_of_another_system_is_taken(ctx, text):
    """Gtk hands every line end out as a newline, so the holder must not look for the very text that it was given."""
    async def go():
        try:
            await clipboard.set_(ctx, {"text": text})
            assert await clipboard.get(ctx, {}) == {"text": text.replace("\r\n", "\n").replace("\r", "\n")}
        finally:
            await clipboard.teardown(ctx.app)
    asyncio.run(go())


def test_copies_that_come_at_once_all_arrive_and_leave_one_holder(ctx, monkeypatch):
    """From two devices, or a double tap: each used to throw out the one before it had said that it has the text."""
    started, real = [], clipboard.programs.start

    async def recording(argv, env=None, **pipes):
        started.append(await real(argv, env, **pipes))
        return started[-1]
    monkeypatch.setattr(clipboard.programs, "start", recording)

    async def go():
        texts = [f"copy {n}" for n in range(5)]
        try:
            await asyncio.gather(*(clipboard.set_(ctx, {"text": text}) for text in texts))
            assert (await clipboard.get(ctx, {}))["text"] in texts
            await asyncio.sleep(0.5)
            assert [one for one in started if one.returncode is None] == [clipboard._owners[ctx.app]]
        finally:
            await clipboard.teardown(ctx.app)
    asyncio.run(go())


@pytest.mark.parametrize("second", ["second", "first"])
def test_the_holder_of_a_text_ends_when_another_takes_the_clipboard(ctx, second):
    async def go():
        await clipboard.set_(ctx, {"text": "first"})
        first = clipboard._owners[ctx.app]
        other = local_ctx({"pc": "girni", "host": "test", "state_dir": (await ctx.env())["XDG_RUNTIME_DIR"] + "/other"})
        try:
            await clipboard.set_(other, {"text": second})
            await asyncio.wait_for(first.wait(), 10)
            assert await clipboard.get(ctx, {}) == {"text": second}
        finally:
            await clipboard.teardown(other.app)
            await clipboard.teardown(ctx.app)
    asyncio.run(go())


def shown(ctx):
    async def go():
        return displays.rows(await displays.state(ctx, await ctx.env()))["monitors"][0]
    return asyncio.run(go())


def test_a_display_change_applies_and_goes_back(ctx, home, monkeypatch):
    """The monitor of Xvfb names no refresh rate, so Keep saves nothing; what a saved layout does at the next login is
    proven on the virtual monitors of `test_desktop_shell.py`."""
    before = shown(ctx)
    other = 2.0 if before["scale"] == 1.0 else 1.0
    wanted = [{"connector": before["connector"], "mode": before["mode"], "x": 0, "y": 0, "scale": other,
               "transform": 0, "primary": True, "enabled": True}]
    steps = {}

    async def guard(ctx_, kind, what, seconds, save, put, restore, keep=None):
        steps.update(saved=await save(), put=put, restore=restore, keep=keep)
        await put()
        return {"id": "c1"}
    monkeypatch.setattr("vpc.agent.context.Ctx.guard", guard)
    asyncio.run(apply.apply(ctx, {"layout": json.dumps(wanted)}))
    assert shown(ctx)["scale"] == other
    asyncio.run(steps["restore"](ctx, steps["saved"]))
    assert shown(ctx)["scale"] == before["scale"]
    asyncio.run(apply.apply(ctx, {"layout": json.dumps(wanted)}))
    with pytest.raises(VpcError, match="refresh rate"):
        asyncio.run(steps["keep"]())
    assert not (Path(home["XDG_CONFIG_HOME"]) / "monitors.xml").exists()
