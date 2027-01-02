"""An open page follows the PC without asking again and again: one listener for all viewers, a message only when
something of the page moved, a burst is not a flood, and the listener comes back after it or a watched service was
restarted. The real helpers on a private bus with a dconf of its own."""
import asyncio
import contextlib
import json
import select
import signal
import subprocess
import time
from pathlib import Path

import pytest
from data.desktop import desktop as fake
from data.desktop.bus import Bus
from data.desktop.page import MUTTER, Page, gone, write
from data.desktop.private import private_env

from vpc.agent.desktop import follow, gs, topic

MOUSE = "org.gnome.desktop.peripherals.mouse"
HERE = Path(__file__).resolve().parent
WATCH = HERE.parent / "agent" / "helpers" / "watch.py"


@pytest.fixture
def bus(tmp_path):
    with Bus(tmp_path) as made:
        made.dconf()
        yield made


@pytest.fixture
def desk(tmp_path, monkeypatch, bus):
    made = fake.Desk(tmp_path)
    made.env |= bus.env
    fake.install(monkeypatch, made)
    return made


def test_a_change_at_the_pc_moves_the_mark_in_the_same_second(desk):
    async def go():
        page = Page(desk, "mouse")
        first = await page.event()
        assert set(first) == {"night", "dnd", "settings_rev"}           # no monitors and no rows: a few bytes
        began = time.monotonic()
        await write(desk, MOUSE, "natural-scroll", True)
        second = await page.event()
        assert second["settings_rev"] != first["settings_rev"] and time.monotonic() - began < 1.5
        await write(desk, "org.gnome.desktop.interface", "cursor-size", 48)         # not of this page
        await page.quiet()
        await write(desk, MOUSE, "natural-scroll", False)
        await write(desk, MOUSE, "natural-scroll", True)        # gone and back before anyone looked: the page may
        assert (await page.event())["settings_rev"] != second["settings_rev"]       # have read it in between
        await page.close()
    asyncio.run(go())


def test_a_burst_of_200_changes_is_not_a_flood(desk, monkeypatch):
    monkeypatch.setattr(follow, "HELPER", HERE / "data" / "desktop" / "flood.py")

    async def go():
        page = Page(desk, "mouse")
        first = await page.event()
        seen = [await page.event(12)]
        with contextlib.suppress(AssertionError):
            while True:
                seen.append(await page.event(3))
        assert len(seen) <= 3, f"{len(seen)} messages for 200 changes"
        assert seen[-1]["settings_rev"] != first["settings_rev"]
        await page.close()
    asyncio.run(go())


def test_one_listener_for_all_viewers_that_ends_with_the_last(desk):
    async def go():
        listener = follow.of(desk.ctx.app)
        assert listener.proc is None                        # nobody looks, nothing runs
        first, second = Page(desk, "mouse"), Page(desk, "dock")
        await first.event(), await second.event()
        proc = listener.proc
        assert proc.returncode is None and len(listener.viewers) == 2
        await first.close()
        await asyncio.sleep(0.3)
        assert proc.returncode is None and listener.proc is proc
        await second.close()
        assert await gone(proc) and listener.proc is None and not listener.viewers
    asyncio.run(go())


def test_the_listener_comes_back_and_reads_what_it_missed(desk):
    async def go():
        page = Page(desk, "mouse")
        first = await page.event()
        old = follow.of(desk.ctx.app).proc
        old.send_signal(signal.SIGSTOP)                 # deaf while the change happens
        await write(desk, MOUSE, "natural-scroll", True)
        old.kill()
        second = await page.event()
        assert second["settings_rev"] != first["settings_rev"]
        assert follow.of(desk.ctx.app).proc.pid != old.pid
        await write(desk, MOUSE, "natural-scroll", False)           # and it follows again
        assert (await page.event())["settings_rev"] != second["settings_rev"]
        await page.close()
    asyncio.run(go())


def test_a_watcher_that_talks_nonsense_is_ended_before_the_next_starts(desk, monkeypatch, tmp_path):
    junk = tmp_path / "junk.py"
    junk.write_text("import time\nprint('junk', flush=True)\ntime.sleep(60)\n")
    started, real = [], follow.programs.start

    async def recording(argv, env=None, **pipes):
        started.append(await real(argv, env, **pipes))
        return started[-1]
    monkeypatch.setattr(follow.programs, "start", recording)
    monkeypatch.setattr(follow, "HELPER", junk)
    monkeypatch.setattr(follow, "ACK", 0.2)

    async def go():
        listener = follow.of(desk.ctx.app)
        await listener.join(follow.Viewer())
        for _ in range(100):
            if len(started) > 1:
                break
            await asyncio.sleep(0.05)
        try:
            assert len(started) > 1 and started[0].returncode is not None, "the old one still runs"
        finally:
            listener.end()
            for proc in started:
                await follow.programs.end(proc)
    asyncio.run(go())


def test_a_page_that_closes_just_as_a_change_comes_still_ends(desk):
    async def go():
        listener = follow.of(desk.ctx.app)
        for turns in range(5):                      # the moments between the change and the page's next step
            page = Page(desk, "mouse")
            await page.event()
            next(iter(listener.viewers)).tell(source="none")
            for _ in range(turns):
                await asyncio.sleep(0)
            page.task.cancel()
            done, _ = await asyncio.wait({page.task}, timeout=3)
            assert done and not listener.viewers, f"still running after {turns} steps"
        await asyncio.sleep(0.5)                    # the last helper ends before the loop does
    asyncio.run(go())


@pytest.mark.parametrize("panel,change", [
    ("dock", lambda desk: desk.extensions.update({"ding@rastersoft.com": False})),
    ("power", lambda desk: desk.bus.update({"ActiveProfile": "performance"})),
    ("sharing", lambda desk: desk.units.update({"ssh.service": "disabled"}))])
def test_a_slow_look_below_the_signals_finds_what_nobody_said(desk, monkeypatch, panel, change):
    monkeypatch.setattr(topic, "AGAIN", 1)

    async def go():
        page = Page(desk, panel)
        first = await page.event()
        await page.quiet(2.5)                       # a look that finds nothing says nothing
        change(desk)
        assert (await page.event())["settings_rev"] != first["settings_rev"]
        await page.close()
    asyncio.run(go())


def test_a_locked_page_has_the_monitors_and_reads_no_setting(desk, monkeypatch):
    asked, real = [], gs.helper

    async def spied(ctx, program, request, env=None):
        asked.append(program)
        return await real(ctx, program, request, env)
    monkeypatch.setattr(gs, "helper", spied)

    async def go():
        screens = Page(desk, "displays", unlocked=False)
        rows = Page(desk, "notifications", unlocked=False)          # a panel whose rows are listed by reading
        assert set(await screens.event()) == {"serial", "monitors", "layout_mode"}
        assert await rows.event() == {}
        assert asked == []
        await screens.close()
        await rows.close()
    asyncio.run(go())


def test_the_helper_hears_keys_and_services_also_after_their_restart(tmp_path, bus):
    env = private_env(tmp_path) | bus.env
    helper = subprocess.Popen(["/usr/bin/python3", "-I", "-B", str(WATCH)], env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, bufsize=0)

    def said() -> dict:
        assert select.select([helper.stdout], [], [], 10)[0], "the helper says nothing"
        return json.loads(helper.stdout.readline())
    keys = [[MOUSE, "speed", None], ["no.such.schema", "key", None], [MOUSE, "no-such-key", None],
            ["org.gnome.desktop.notifications.application", "enable", "no slashes"]]   # the last three may not end it
    try:
        helper.stdin.write(json.dumps({"seq": 1, "keys": keys}).encode() + b"\n")
        assert said() == {"watching": 1}
        subprocess.run(["gsettings", "set", MOUSE, "speed", "0.5"], env=env, check=True)
        assert said() == {"changed": [MOUSE, "speed", None]}
        first = bus.service(*MUTTER)
        assert said() == {"from": "monitors"}               # the service appeared
        first.send_signal(signal.SIGUSR1)
        assert said() == {"from": "monitors"}
        first.kill()
        first.wait()
        again = bus.service(*MUTTER)
        assert said() == {"from": "monitors"}               # back after its restart
        again.send_signal(signal.SIGUSR1)
        assert said() == {"from": "monitors"}
        helper.stdin.close()
        assert helper.wait(5) == 0                          # it does not outlive the agent
    finally:
        helper.kill()
        helper.wait()
